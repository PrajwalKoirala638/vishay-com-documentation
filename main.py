#!/usr/bin/env python3
# Vishay Online Literature PDF Scraper.
# Crawls the Vishay online literature library with Playwright and saves every PDF into ./PDFs/.
# Filenames come from the FINAL resolved PDF URL, never from the document title.
# All progress is stored in exactly one SQLite file (scraper.db) so runs are resumable.
# Setup: pip install playwright   then   playwright install chromium
# Run:   python3 main.py

from __future__ import annotations  # Allow modern type hints on older Python versions

import contextlib  # Context managers and exception suppression
import dataclasses  # Simple data container classes
import hashlib  # Deterministic hashes for fallback and collision filenames
import logging  # Console logging
import os  # Low level file operations (fsync, link, replace)
import posixpath  # URL path manipulation
import re  # Regular expressions
import signal  # Termination signal handling
import sqlite3  # Persistent database
import sys  # Standard output and exit codes
import tempfile  # Temporary files for safe downloads
import time  # Sleeping between retries
import unicodedata  # Accent stripping for filenames
from datetime import datetime, timezone  # UTC timestamps
from pathlib import Path  # Object oriented file paths
from urllib.parse import unquote, urljoin, urlparse, urlunparse  # URL parsing helpers

from playwright.sync_api import (  # Playwright synchronous API
    Browser,  # Browser type used in type hints
    BrowserContext,  # Browser context type used in type hints
    Download,  # Download type used in type hints
    Page,  # Page type used in type hints
    Response,  # Response type used in type hints
    Error as PlaywrightError,  # Base Playwright exception
    TimeoutError as PlaywrightTimeoutError,  # Playwright timeout exception
    sync_playwright,  # Entry point that starts Playwright
)  # End of the Playwright import

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_URL = "https://www.vishay.com"  # Base URL used to build absolute links
LIBRARY_URL = f"{BASE_URL}/en/how/onlineliterature/online-libraries/"  # Page that lists all literature

PROJECT_DIRECTORY = Path(__file__).resolve().parent  # Folder that contains this script
DATABASE_PATH = PROJECT_DIRECTORY / "scraper.db"  # The single SQLite database file
PDF_DIRECTORY = PROJECT_DIRECTORY / "PDFs"  # Folder that receives downloaded PDFs

BROWSER_HEADLESS_MODE_ENABLED: bool = True  # Run the browser without a visible window
BROWSER_USER_AGENT = (  # User agent string sent with every request
    "Mozilla/5.0 (X11; CrOS x86_64 14541.0.0) AppleWebKit/537.36 "  # First half of the user agent
    "(KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36"  # Second half of the user agent
)  # End of the user agent

ROWS_PER_PAGE_VALUE = "100"  # Page size to select in the dropdown
ROWS_PER_PAGE_SELECTOR = "#rowsPerPage"  # Dropdown that controls the page size
PRIMARY_LINK_SELECTOR = (
    "table a[href*='/doc']"  # Document links inside the literature table
)
FALLBACK_LINK_SELECTOR = (
    "a[href*='/doc']"  # Broader selector used if the table markup changes
)
NEXT_BUTTON_SELECTOR = "button[id^='GeneralTable_vshNextBtn']"  # Stable prefix of the generated Next button id
COOKIE_BANNER_CONTAINER_SELECTOR = (
    "#onetrust-consent-sdk"  # OneTrust consent overlay that blocks pointer events
)
COOKIE_BANNER_BUTTON_SELECTORS = (  # Buttons that close the banner, tried in order (reject first)
    "#onetrust-reject-all-handler",  # "Reject All" on the main banner
    ".ot-pc-refuse-all-handler",  # "Reject All" in the preference center
    "#onetrust-accept-btn-handler",  # "Accept All" on the main banner
    "#accept-recommended-btn-handler",  # "Allow All" in the preference center
)  # End of the button selectors
COOKIE_BANNER_REMOVAL_SCRIPT = (  # Browser script that deletes the overlay and its dark filter
    r"() => document.querySelectorAll("  # Find every overlay element
    r"'#onetrust-consent-sdk, .onetrust-pc-dark-filter').forEach(element => element.remove())"  # Remove them
)  # End of the script
COOKIE_BANNER_CLICK_TIMEOUT_MILLISECONDS = (
    3_000  # Maximum time to click a banner button
)
PAGINATION_INFORMATION_PATTERN = re.compile(  # Matches "Showing 1 to 100 of 5327 entries"
    r"Showing\s+([\d,]+)\s+to\s+([\d,]+)\s+of\s+([\d,]+)\s+entries"  # Three captured numbers
)  # End of the pattern

NAVIGATION_TIMEOUT_MILLISECONDS = 60_000  # Maximum time to load a page
ELEMENT_TIMEOUT_MILLISECONDS = 30_000  # Maximum time to find an element
PAGE_UPDATE_TIMEOUT_MILLISECONDS = 30_000  # Maximum time for the table to update
LOAD_STATE_TIMEOUT_MILLISECONDS = 15_000  # Maximum time to wait for a page load event
DOWNLOAD_EVENT_TIMEOUT_MILLISECONDS = (
    10_000  # Maximum time to wait for a browser download to start
)
POPUP_DOWNLOAD_TIMEOUT_MILLISECONDS = (
    3_000  # Maximum time to wait for a download from a popup
)
REQUEST_TIMEOUT_MILLISECONDS = 60_000  # Maximum time for a direct request

MAXIMUM_DOCUMENT_ATTEMPTS = 3  # Attempts per document for temporary failures
RETRY_BACKOFF_SECONDS = (2, 5)  # Delays between those attempts
MAXIMUM_BROWSER_RESTARTS = 5  # Browser relaunches allowed after crashes

PDF_CONTENT_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/acrobat",
    "application/vnd.pdf",
}  # PDF types
GENERIC_BINARY_CONTENT_TYPES = {
    "application/octet-stream",
    "binary/octet-stream",
    "application/download",
}  # Ambiguous types
IGNORED_RESOURCE_TYPES = {
    "image",
    "stylesheet",
    "font",
    "media",
    "script",
}  # Responses that can never be PDFs
UNUSABLE_URL_FILENAMES = {"", "doc", "docs"}  # URL names that carry no real filename
MAXIMUM_FILENAME_STEM_LENGTH = 150  # Longest allowed filename stem

STATUS_PENDING = "pending"  # Discovered but not processed yet
STATUS_DOWNLOADING = "downloading"  # PDF found and being written
STATUS_DOWNLOADED = "downloaded"  # PDF saved successfully
STATUS_NOT_PDF = "not_pdf"  # Document is not a PDF
STATUS_FAILED = "failed"  # Processing failed and will be retried next run

UPDATABLE_COLUMNS = {
    "resolved_pdf_url",
    "filename",
    "status",
    "file_size",
}  # Whitelist for dynamic UPDATE statements

DOCUMENT_LINK_EXTRACTION_SCRIPT = (  # Browser script returning [href, title] pairs
    r"elements => elements.map(element => ["  # Start of the mapping function
    r"element.getAttribute('href'), "  # First pair item: the link target
    r"(element.textContent || '').replace(/\s+/g, ' ').trim()"  # Second pair item: the cleaned title
    r"])"  # End of the pair
)  # End of the script
PAGE_SIZE_READY_SCRIPT = (  # Browser script that is true once the table shows the requested page size
    r"(pageSize) => {"  # Start of the function
    r"const match = document.body.innerText.match("  # Find the pagination text
    r"/Showing\s+([\d,]+)\s+to\s+([\d,]+)\s+of\s+([\d,]+)\s+entries/);"  # Pagination regular expression
    r"if (!match) { return false; }"  # Not rendered yet
    r"const toNumber = (value) => parseInt(value.replace(/,/g, ''), 10);"  # Number parser
    r"const firstEntry = toNumber(match[1]);"  # First displayed entry
    r"const lastEntry = toNumber(match[2]);"  # Last displayed entry
    r"const totalEntries = toNumber(match[3]);"  # Total entries
    r"return totalEntries === 0 || (lastEntry - firstEntry + 1) === Math.min(pageSize, totalEntries);"  # Ready check
    r"}"  # End of the function
)  # End of the script
PAGE_CHANGED_SCRIPT = (  # Browser script that is true once the pagination text differs from the old text
    r"(previousText) => {"  # Start of the function
    r"const match = document.body.innerText.match("  # Find the pagination text
    r"/Showing\s+[\d,]+\s+to\s+[\d,]+\s+of\s+[\d,]+\s+entries/);"  # Pagination regular expression
    r"return !!match && match[0] !== previousText;"  # Changed check
    r"}"  # End of the function
)  # End of the script
FIRST_LINK_CHANGED_SCRIPT = (  # Browser script that is true once the first link differs from the old one
    r"([selector, previousHyperlinkReference]) => {"  # Start of the function
    r"const link = document.querySelector(selector);"  # First link in the table
    r"return !!link && link.getAttribute('href') !== previousHyperlinkReference;"  # Changed check
    r"}"  # End of the function
)  # End of the script

logger = logging.getLogger("vishay_scraper")  # Module level logger


# ---------------------------------------------------------------------------
# Exceptions and data containers
# ---------------------------------------------------------------------------


class TemporaryDocumentError(Exception):  # Failure worth retrying
    """Timeouts, server errors and incomplete bodies."""  # Describes the class


class PermanentDocumentError(Exception):  # Failure not worth retrying in this run
    """Client errors such as HTTP 404."""  # Describes the class


class BrowserCrashedError(Exception):  # The browser must be restarted
    """Raised when the browser or listing page is gone."""  # Describes the class


class UnexpectedPaginationError(Exception):  # Pagination behaved unexpectedly
    """Raised when the pagination controls or text are not as expected."""  # Describes the class


@dataclasses.dataclass  # Generate the constructor automatically
class PaginationInformation:  # Parsed "Showing X to Y of Z entries" text
    first_entry: int  # First displayed entry number
    last_entry: int  # Last displayed entry number
    total_entries: int  # Total entries reported by the website
    displayed_text: str  # The original matched text

    @property  # Computed attribute
    def entries_on_page(self) -> int:  # Number of entries displayed on the page
        return max(0, self.last_entry - self.first_entry + 1)  # Inclusive range size

    @property  # Computed attribute
    def remaining_entries(self) -> int:  # Entries after the current page
        return max(0, self.total_entries - self.last_entry)  # Never negative


@dataclasses.dataclass  # Generate the constructor automatically
class InspectionResult:  # Outcome of visiting one document URL
    is_pdf: bool  # Whether the document is a PDF
    resolved_url: str | None = None  # Final PDF URL after redirects
    content: bytes | None = None  # PDF bytes observed by the browser
    existing_filename: str | None = (
        None  # Set when the file already exists locally and was not downloaded
    )


@dataclasses.dataclass  # Generate the constructor automatically
class ScrapeStatistics:  # Counters printed in the final summary
    pages_processed: int = 0  # Pagination pages completed
    entries_encountered: int = 0  # Table entries covered by completed pages
    unique_document_urls: set = dataclasses.field(
        default_factory=set
    )  # Every distinct document URL seen
    skipped_already_processed: int = 0  # URLs skipped because SQLite already had them
    pdfs_identified: int = 0  # Documents confirmed as PDFs
    non_pdf_documents: int = 0  # Documents that are not PDFs
    pdfs_downloaded: int = 0  # PDFs newly written to disk
    existing_files_skipped: int = 0  # PDFs skipped because an identical file existed
    duplicate_pdf_urls: int = 0  # Documents resolving to an already downloaded PDF URL
    failed_downloads: int = 0  # Documents that ended as failed
    downloaded_bytes: int = 0  # Total bytes written to disk
    current_page: int = 1  # Pagination page currently being processed
    last_completed_page: int = 0  # Highest page fully processed
    browser_restarts: int = 0  # Browser relaunches after crashes
    maintenance_operations: list = dataclasses.field(
        default_factory=list
    )  # Database maintenance performed


# ---------------------------------------------------------------------------
# Logging and small helpers
# ---------------------------------------------------------------------------


def configure_logging() -> None:  # Console only DEBUG logging
    console_handler = logging.StreamHandler(
        sys.stdout
    )  # Send log records to the console
    console_handler.setFormatter(  # Attach the record format
        logging.Formatter(
            "%(asctime)s - %(levelname)s - %(funcName)s - %(message)s",
            "%Y-%m-%d %H:%M:%S",
        )  # Timestamp, level, function, message
    )  # End of setFormatter
    root_logger = logging.getLogger()  # The root logger
    root_logger.handlers.clear()  # Remove any default handlers
    root_logger.setLevel(logging.DEBUG)  # Log everything
    root_logger.addHandler(console_handler)  # Activate the console handler


def install_signal_handlers() -> None:  # Make SIGTERM behave like Ctrl+C
    def raise_keyboard_interrupt(
        signal_number, stack_frame
    ):  # Handler invoked on SIGTERM
        raise KeyboardInterrupt(
            f"Received signal {signal_number}"
        )  # Reuse the normal interruption path

    with contextlib.suppress(
        ValueError, OSError
    ):  # Ignore platforms that cannot set this handler
        signal.signal(signal.SIGTERM, raise_keyboard_interrupt)  # Register the handler


def utc_timestamp() -> str:  # Current time for the updated_at column
    return datetime.now(timezone.utc).isoformat(timespec="seconds")  # ISO 8601 in UTC


def format_bytes(byte_count: int) -> str:  # Human readable size
    size = float(byte_count)  # Work with a float
    for unit in ("B", "KB", "MB"):  # Try the smaller units first
        if size < 1024:  # Small enough for this unit
            return (
                f"{size:.0f} {unit}" if unit == "B" else f"{size:.2f} {unit}"
            )  # No decimals for bytes
        size /= 1024  # Move to the next unit
    return f"{size:.2f} GB"  # Everything larger is gigabytes


def is_browser_crash(
    error: BaseException,
) -> bool:  # Detect errors meaning the browser is gone
    message = str(error)  # Error text
    crash_markers = (  # Known crash messages
        "Target closed",  # Page or browser closed
        "Target page, context or browser has been closed",  # Modern close message
        "Browser has been closed",  # Browser closed
        "browser has disconnected",  # Browser disconnected
        "Connection closed",  # Driver connection lost
        "Page crashed",  # Renderer crashed
    )  # End of markers
    return any(
        marker in message for marker in crash_markers
    )  # True when any marker appears


def has_pdf_signature(content: bytes) -> bool:  # PDF files start with %PDF-
    return content.startswith(b"%PDF-")  # Signature check


# ---------------------------------------------------------------------------
# Filename handling
# ---------------------------------------------------------------------------


def sanitize_filename_stem(
    raw_stem: str,
) -> str:  # Only a-z, 0-9 and single underscores
    ascii_text = (
        unicodedata.normalize("NFKD", raw_stem)
        .encode("ascii", "ignore")
        .decode("ascii")
    )  # Strip accents
    sanitized_stem = re.sub(r"[^a-z0-9]+", "_", ascii_text.lower()).strip(
        "_"
    )  # Collapse everything else to underscores
    return sanitized_stem[:MAXIMUM_FILENAME_STEM_LENGTH].strip(
        "_"
    )  # Limit length and trim underscores


def build_fallback_filename_stem(
    document_url: str, resolved_pdf_url: str
) -> str:  # Stable name when the URL has none
    for candidate_url in (document_url, resolved_pdf_url):  # Prefer the document URL
        parsed_url = urlparse(candidate_url)  # Split the URL into parts
        identifier_match = re.search(r"\d+", parsed_url.query) or re.search(
            r"\d+", parsed_url.path
        )  # Look for a document ID
        if identifier_match:  # An ID was found
            return (
                f"vishay_document_{identifier_match.group(0)}"  # Name based on the ID
            )
    return f"vishay_document_{hashlib.sha1(document_url.encode('utf-8')).hexdigest()[:12]}"  # Last resort: URL hash


def build_filename_from_pdf_url(
    resolved_pdf_url: str, document_url: str
) -> str:  # Filename from the FINAL PDF URL
    path_filename = unquote(
        posixpath.basename(urlparse(resolved_pdf_url).path)
    )  # Decoded last path segment
    filename_stem, file_extension = posixpath.splitext(
        path_filename
    )  # Separate name and extension
    raw_stem = (
        filename_stem if file_extension.lower() == ".pdf" else path_filename
    )  # Keep whole name when not .pdf
    sanitized_stem = ""  # Start empty
    if raw_stem.lower() not in UNUSABLE_URL_FILENAMES:  # Only real names are sanitized
        sanitized_stem = sanitize_filename_stem(raw_stem)  # Apply the naming rules
    if not sanitized_stem:  # Nothing usable remained
        sanitized_stem = build_fallback_filename_stem(
            document_url, resolved_pdf_url
        )  # Use the deterministic fallback
        logger.warning(
            "No usable filename in %s; using fallback '%s'",
            resolved_pdf_url,
            sanitized_stem,
        )  # Report it
    filename = f"{sanitized_stem}.pdf"  # Always end with .pdf
    logger.debug(
        "Filename sanitization: '%s' -> '%s'", path_filename, filename
    )  # Show before and after
    return filename  # Sanitized filename


def canonicalize_pdf_url(
    pdf_url: str,
) -> str:  # One identity per PDF, however its URL is written
    parsed_url = urlparse(pdf_url)  # Split the URL into parts
    return urlunparse(
        ("https", parsed_url.netloc.lower(), parsed_url.path, "", "", "")
    )  # Same scheme, lowercase host, no query or fragment


def build_collision_filename(
    filename_stem: str, canonical_pdf_url: str, suffix_length: int = 8
) -> str:  # Name for a different PDF sharing a base name
    url_digest = hashlib.sha1(
        canonical_pdf_url.encode("utf-8")
    ).hexdigest()  # Hash of the canonical URL
    return f"{filename_stem}_{url_digest[:suffix_length]}.pdf"  # The same URL always produces the same name


# ---------------------------------------------------------------------------
# SQLite
# ---------------------------------------------------------------------------


@contextlib.contextmanager  # Turn the generator into a context manager
def database_transaction(connection: sqlite3.Connection):  # Explicit transaction helper
    connection.execute("BEGIN IMMEDIATE")  # Start a write transaction
    try:  # Run the caller's statements
        yield  # Hand control to the with block
    except BaseException:  # Anything went wrong, including interruption
        with contextlib.suppress(
            sqlite3.Error
        ):  # Rolling back must not hide the real error
            connection.execute("ROLLBACK")  # Undo partial changes
        raise  # Re-raise the original error
    else:  # The block finished cleanly
        connection.execute("COMMIT")  # Make the changes durable


def initialize_database() -> sqlite3.Connection:  # Open and prepare scraper.db
    logger.debug(
        "Initializing SQLite database at %s", DATABASE_PATH
    )  # Log the location
    connection = sqlite3.connect(
        DATABASE_PATH, isolation_level=None
    )  # Autocommit mode keeps VACUUM possible
    connection.row_factory = sqlite3.Row  # Access columns by name
    journal_mode = connection.execute("PRAGMA journal_mode = DELETE").fetchone()[
        0
    ]  # No WAL or SHM files
    connection.execute("PRAGMA synchronous = FULL")  # Prioritize crash safety
    connection.execute("PRAGMA temp_store = MEMORY")  # Keep temporary data in memory
    connection.execute("PRAGMA foreign_keys = ON")  # Enforce constraints
    logger.debug(
        "SQLite pragmas applied: journal_mode=%s synchronous=FULL", journal_mode
    )  # Log the settings

    with database_transaction(connection):  # Create the schema atomically
        connection.execute(  # Compact documents table
            "CREATE TABLE IF NOT EXISTS documents ("  # Table header
            "id INTEGER PRIMARY KEY, "  # Primary key
            "document_url TEXT NOT NULL UNIQUE, "  # Original document URL
            "resolved_pdf_url TEXT, "  # Final PDF URL
            "filename TEXT, "  # Local filename
            "status TEXT NOT NULL DEFAULT 'pending' "  # Processing status
            "CHECK (status IN ('pending', 'downloading', 'downloaded', 'not_pdf', 'failed')), "  # Allowed statuses
            "file_size INTEGER, "  # Size in bytes
            "updated_at TEXT NOT NULL)"  # Last update time
        )  # End of CREATE TABLE
        connection.execute(
            "CREATE INDEX IF NOT EXISTS index_documents_resolved_pdf_url ON documents (resolved_pdf_url)"
        )  # Duplicate lookups
        connection.execute(
            "CREATE INDEX IF NOT EXISTS index_documents_filename ON documents (filename)"
        )  # Collision lookups

    with database_transaction(connection):  # Reset interrupted work atomically
        interrupted_count = connection.execute(  # Rows left half finished by an interruption
            "UPDATE documents SET status = ?, updated_at = ? WHERE status = ?",  # Parameterized update
            (
                STATUS_PENDING,
                utc_timestamp(),
                STATUS_DOWNLOADING,
            ),  # Values for the placeholders
        ).rowcount  # Number of rows changed
    if interrupted_count:  # Some rows were reset
        logger.warning(
            "Reset %d interrupted 'downloading' records to 'pending'", interrupted_count
        )  # Report it

    status_counts = connection.execute(
        "SELECT status, COUNT(*) FROM documents GROUP BY status"
    ).fetchall()  # Existing progress
    logger.debug(
        "Database ready. Records by status: %s",
        {row[0]: row[1] for row in status_counts} or "none",
    )  # Log it
    return connection  # Ready to use


def get_document_record(
    connection: sqlite3.Connection, document_url: str
):  # Fetch one record
    return connection.execute(
        "SELECT * FROM documents WHERE document_url = ?", (document_url,)
    ).fetchone()  # None if missing


def insert_discovered_documents(
    connection: sqlite3.Connection, document_urls: list[str]
) -> None:  # Register new URLs
    timestamp = utc_timestamp()  # One timestamp for the batch
    with database_transaction(connection):  # Single transaction for the batch
        connection.executemany(  # Insert every URL
            "INSERT OR IGNORE INTO documents (document_url, status, updated_at) VALUES (?, ?, ?)",  # Keep existing rows
            [
                (document_url, STATUS_PENDING, timestamp)
                for document_url in document_urls
            ],  # One tuple per URL
        )  # End of executemany
    logger.debug(
        "Registered %d discovered URLs in SQLite (existing rows ignored)",
        len(document_urls),
    )  # Log the count


def update_document_record(
    connection: sqlite3.Connection, document_url: str, **fields
) -> None:  # Update chosen columns
    unknown_columns = set(fields) - UPDATABLE_COLUMNS  # Columns that are not allowed
    if unknown_columns:  # Reject unexpected columns
        raise ValueError(f"Unsupported column(s): {unknown_columns}")  # Fail loudly
    fields["updated_at"] = utc_timestamp()  # Always refresh the timestamp
    assignments = ", ".join(
        f"{column_name} = ?" for column_name in fields
    )  # Names are whitelisted; values stay bound
    with database_transaction(connection):  # Atomic update
        connection.execute(  # Run the update
            f"UPDATE documents SET {assignments} WHERE document_url = ?",  # Parameterized statement
            (*fields.values(), document_url),  # Values followed by the key
        )  # End of execute
    logger.debug(
        "Database update for %s: %s",
        document_url,
        {name: value for name, value in fields.items() if name != "updated_at"},
    )  # Log it


def is_document_already_processed(
    connection: sqlite3.Connection, document_url: str
) -> bool:  # Skip check
    record = get_document_record(connection, document_url)  # Look the URL up
    if record is None:  # Never seen before
        logger.debug("URL not present in SQLite yet: %s", document_url)  # Log it
        return False  # Must be processed
    logger.debug(
        "URL present in SQLite with status '%s': %s", record["status"], document_url
    )  # Log the status
    if record["status"] == STATUS_NOT_PDF:  # Already known not to be a PDF
        return True  # Skip it
    elif record["status"] == STATUS_DOWNLOADED:  # Already downloaded
        if (
            record["filename"] and (PDF_DIRECTORY / record["filename"]).is_file()
        ):  # The file still exists
            return True  # Skip it
        logger.warning(
            "Record is 'downloaded' but '%s' is missing; reprocessing %s",
            record["filename"],
            document_url,
        )  # Heal it
    return False  # Everything else is processed again


def find_downloaded_record_by_resolved_url(
    connection, resolved_pdf_url: str, excluding_document_url: str
):  # Duplicate PDF lookup
    matching_rows = connection.execute(  # Other documents that resolved to the same PDF
        "SELECT * FROM documents WHERE resolved_pdf_url = ? AND status = ? AND document_url != ?",  # Parameterized query
        (
            resolved_pdf_url,
            STATUS_DOWNLOADED,
            excluding_document_url,
        ),  # Values for the placeholders
    ).fetchall()  # Read all rows
    for row in matching_rows:  # Check each candidate
        if (
            row["filename"] and (PDF_DIRECTORY / row["filename"]).is_file()
        ):  # Its file must still exist
            return row  # Reuse this record
    return None  # No usable duplicate


def is_filename_claimed_by_other_pdf(
    connection, filename: str, resolved_pdf_url: str
) -> bool:  # Collision check
    row = connection.execute(  # Another PDF already owns this filename?
        "SELECT 1 FROM documents WHERE filename = ? AND resolved_pdf_url != ? AND status IN (?, ?) LIMIT 1",  # Parameterized query
        (
            filename,
            resolved_pdf_url,
            STATUS_DOWNLOADED,
            STATUS_DOWNLOADING,
        ),  # Values for the placeholders
    ).fetchone()  # Read one row
    return row is not None  # True when claimed


def find_existing_local_filename(
    connection, resolved_pdf_url: str, document_url: str
) -> str | None:  # Is this PDF already on disk?
    canonical_pdf_url = canonicalize_pdf_url(
        resolved_pdf_url
    )  # Compare URLs by identity, not by spelling
    downloaded_rows = connection.execute(  # Records that already saved exactly this PDF
        "SELECT filename FROM documents WHERE resolved_pdf_url = ? AND status = ? AND filename IS NOT NULL",  # Parameterized query
        (canonical_pdf_url, STATUS_DOWNLOADED),  # Values for the placeholders
    ).fetchall()  # Read all rows
    for row in downloaded_rows:  # Check each record
        if (PDF_DIRECTORY / row["filename"]).is_file():  # The saved file still exists
            return row["filename"]  # No download needed
    candidate_filename = build_filename_from_pdf_url(
        canonical_pdf_url, document_url
    )  # Plain name this URL would get
    own_collision_filename = build_collision_filename(
        candidate_filename[: -len(".pdf")], canonical_pdf_url
    )  # Name this URL gets when the plain one is taken
    for local_filename in (
        own_collision_filename,
        candidate_filename,
    ):  # This URL's own name is unambiguous, so check it first
        local_path = PDF_DIRECTORY / local_filename  # Full path of the name
        if (
            local_path.is_file()
            and local_path.stat().st_size > 0
            and not is_filename_claimed_by_other_pdf(
                connection, local_filename, canonical_pdf_url
            )
        ):  # Exists and is not another PDF's file
            return local_filename  # No download needed
    return None  # The file must be downloaded


def perform_database_maintenance(
    connection: sqlite3.Connection, statistics: ScrapeStatistics
) -> None:  # Optimize and compact
    size_before = DATABASE_PATH.stat().st_size  # Size before maintenance
    logger.debug(
        "Running database maintenance (size before: %s)", format_bytes(size_before)
    )  # Log it
    connection.execute("PRAGMA optimize")  # Refresh query planner statistics
    statistics.maintenance_operations.append(
        "PRAGMA optimize"
    )  # Remember for the summary
    logger.debug("PRAGMA optimize completed")  # Log it
    connection.execute("VACUUM")  # Rebuild the file compactly
    statistics.maintenance_operations.append("VACUUM")  # Remember for the summary
    logger.debug(
        "VACUUM completed (size after: %s)", format_bytes(DATABASE_PATH.stat().st_size)
    )  # Log it


# ---------------------------------------------------------------------------
# Filesystem
# ---------------------------------------------------------------------------


def remove_stale_partial_downloads() -> (
    None
):  # Clean up temp files from interrupted runs
    for partial_file in PDF_DIRECTORY.glob(
        "download_*.part"
    ):  # Every leftover temp file
        logger.warning(
            "Removing stale partial download: %s", partial_file.name
        )  # Report it
        with contextlib.suppress(OSError):  # Deletion failures are not fatal
            partial_file.unlink()  # Delete the file


def file_matches_content(
    path: Path, content: bytes
) -> bool:  # Byte for byte comparison
    try:  # The file may disappear or be unreadable
        return (
            path.stat().st_size == len(content) and path.read_bytes() == content
        )  # Compare size first, then bytes
    except OSError:  # Unreadable file
        return False  # Treat as different


def find_identical_file_in_directory(
    content: bytes,
) -> str | None:  # Same bytes already saved under any name?
    for existing_path in PDF_DIRECTORY.glob("*.pdf"):  # Every saved PDF
        if file_matches_content(
            existing_path, content
        ):  # Compares size first, bytes only on equal size
            return existing_path.name  # Reuse this file
    return None  # Genuinely new content


def write_pdf_atomically(
    content: bytes, destination: Path
) -> None:  # Write without ever overwriting
    PDF_DIRECTORY.mkdir(parents=True, exist_ok=True)  # Make sure the folder exists
    file_descriptor, temporary_name = tempfile.mkstemp(
        dir=PDF_DIRECTORY, prefix="download_", suffix=".part"
    )  # Temp file next to the target
    temporary_path = Path(temporary_name)  # Path version of the temp name
    logger.debug(
        "Writing %s to temporary file %s",
        format_bytes(len(content)),
        temporary_path.name,
    )  # Log progress
    try:  # Always clean the temp file afterwards
        with os.fdopen(
            file_descriptor, "wb"
        ) as temporary_file:  # Open the descriptor for writing
            temporary_file.write(content)  # Write the PDF bytes
            temporary_file.flush()  # Push Python buffers to the operating system
            os.fsync(temporary_file.fileno())  # Force the data onto disk

        written_size = temporary_path.stat().st_size  # Size actually written
        with open(temporary_path, "rb") as written_file:  # Read the file back
            written_signature_is_valid = has_pdf_signature(
                written_file.read(5)
            )  # Check the signature on disk
        if (
            written_size == 0
            or written_size != len(content)
            or not written_signature_is_valid
        ):  # Validation failed
            raise OSError(
                f"Temporary file failed validation (size={written_size})"
            )  # Never publish it

        try:  # Publish the file
            os.link(
                temporary_path, destination
            )  # Atomic and fails if the destination exists
        except FileExistsError:  # Someone created the destination first
            raise  # Never overwrite
        except OSError as link_error:  # Hard links unsupported on this filesystem
            logger.debug(
                "Hard link unavailable (%s); using atomic rename", link_error
            )  # Explain the fallback
            if destination.exists():  # Still never overwrite
                raise FileExistsError(str(destination))  # Report the collision
            os.replace(temporary_path, destination)  # Atomic rename
        logger.debug(
            "Download complete: %s (%s)", destination.name, format_bytes(written_size)
        )  # Log completion
    finally:  # Runs on success and failure
        with contextlib.suppress(OSError):  # Temp file may already be gone
            temporary_path.unlink()  # Remove the temp file


def choose_destination_filename(
    connection, candidate_filename: str, canonical_pdf_url: str
) -> str:  # Collision handling
    filename_stem = candidate_filename[: -len(".pdf")]  # Name without extension
    attempt_filename = candidate_filename  # First try the plain name
    suffix_length = 8  # Start with eight hash characters
    while True:  # Loop until a safe name is found
        name_is_free = (
            not is_filename_claimed_by_other_pdf(
                connection, attempt_filename, canonical_pdf_url
            )
            and not (PDF_DIRECTORY / attempt_filename).exists()
        )  # Unclaimed and not on disk
        if name_is_free:  # Safe to use
            return attempt_filename  # Final name
        logger.warning(
            "Filename collision for '%s' (resolved URL %s)",
            attempt_filename,
            canonical_pdf_url,
        )  # Report it
        if suffix_length > 40:  # A SHA-1 hex digest has only 40 characters
            raise OSError(
                f"Unable to generate a unique filename for {canonical_pdf_url}"
            )  # Give up
        attempt_filename = build_collision_filename(
            filename_stem, canonical_pdf_url, suffix_length
        )  # Deterministic suffixed name
        suffix_length += 4  # Use a longer suffix next time


# ---------------------------------------------------------------------------
# Document inspection (navigation and PDF detection)
# ---------------------------------------------------------------------------


def summarize_headers(response: Response) -> dict:  # Only the headers worth logging
    response_headers = response.headers  # Lowercase header dictionary
    relevant_names = (
        "content-type",
        "content-length",
        "content-disposition",
        "content-encoding",
        "location",
    )  # Interesting headers
    return {
        name: response_headers[name]
        for name in relevant_names
        if name in response_headers
    }  # Present ones only


def log_redirect_chain(
    response: Response,
) -> None:  # Show how redirects led to the final URL
    redirect_urls = []  # URLs visited before the final one
    previous_request = (
        response.request.redirected_from
    )  # The request that redirected here
    while previous_request is not None:  # Walk back through the chain
        redirect_urls.append(previous_request.url)  # Remember each URL
        previous_request = previous_request.redirected_from  # Step further back
    if redirect_urls:  # Redirects happened
        logger.debug(
            "Redirect chain: %s -> %s",
            " -> ".join(reversed(redirect_urls)),
            response.url,
        )  # Oldest first
    else:  # No redirects
        logger.debug("No redirects; response URL: %s", response.url)  # Log the URL


def is_pdf_candidate_response(
    response: Response,
) -> bool:  # Cheap pre-filter before reading the body
    try:  # Response objects can fail if the page closed
        if (
            response.status != 200
            or response.request.resource_type in IGNORED_RESOURCE_TYPES
        ):  # Cannot be the PDF
            return False  # Reject it
        response_headers = response.headers  # Lowercase header dictionary
        content_type = (
            response_headers.get("content-type", "").split(";")[0].strip().lower()
        )  # Bare media type
        content_disposition = response_headers.get(
            "content-disposition", ""
        ).lower()  # Attachment details
        url_path = urlparse(response.url).path.lower()  # URL path in lowercase
        is_candidate = (  # Any one signal makes it a candidate
            content_type in PDF_CONTENT_TYPES  # Declared PDF
            or content_type in GENERIC_BINARY_CONTENT_TYPES  # Ambiguous binary
            or url_path.endswith(".pdf")  # PDF extension
            or ".pdf" in content_disposition  # PDF attachment name
        )  # End of the signals
        if is_candidate:  # Worth logging
            logger.debug(
                "Content-type detection: candidate %s (content-type='%s')",
                response.url,
                content_type,
            )  # Log it
        return is_candidate  # Final decision
    except PlaywrightError:  # Response no longer readable
        return False  # Not a candidate


def extract_pdf_from_downloads(
    downloads: list[Download], responses: list[Response]
) -> InspectionResult | None:  # Reuse browser downloads
    for download in reversed(downloads):  # Newest download first
        try:  # Reading can fail
            failure_reason = (
                download.failure()
            )  # Waits for completion; None means success
            if failure_reason:  # The download failed
                logger.warning(
                    "Browser download failed (%s): %s", failure_reason, download.url
                )  # Report it
                continue  # Try the next download
            content = Path(download.path()).read_bytes()  # Read the downloaded file
        except PlaywrightError as error:  # Playwright could not provide the file
            if is_browser_crash(error):  # The browser itself died
                raise  # Let the caller restart it
            logger.warning(
                "Could not read browser download %s: %s", download.url, error
            )  # Report it
            continue  # Try the next download
        if not content or not has_pdf_signature(content):  # Not a valid PDF
            logger.debug(
                "PDF validation failed for download %s (%s)",
                download.url,
                format_bytes(len(content)),
            )  # Log it
            continue  # Try the next download
        final_response = next(
            (
                response
                for response in reversed(responses)
                if is_pdf_candidate_response(response)
            ),
            None,
        )  # Final URL after redirects
        resolved_url = (
            final_response.url if final_response is not None else download.url
        )  # Prefer the response URL
        logger.debug(
            "PDF validation passed: download of %s from %s",
            format_bytes(len(content)),
            resolved_url,
        )  # Log it
        return InspectionResult(True, resolved_url, content)  # Valid PDF
    return None  # No download qualified


def extract_pdf_from_responses(
    responses: list[Response],
) -> InspectionResult | None:  # Reuse observed response bodies
    for response in reversed(responses):  # Newest response first
        if not is_pdf_candidate_response(response):  # Cheap filter
            continue  # Skip non candidates
        try:  # Reading the body can fail
            body = response.body()  # Body already fetched by the browser
        except PlaywrightError as error:  # Body unavailable
            if is_browser_crash(error):  # The browser itself died
                raise  # Let the caller restart it
            logger.warning(
                "Response body unavailable for %s: %s", response.url, error
            )  # Report it
            continue  # Try the next response
        if not body or not has_pdf_signature(body):  # Not a PDF after all
            logger.debug(
                "PDF validation failed: %s lacks the %%PDF- signature", response.url
            )  # Log it
            continue  # Try the next response
        declared_length = response.headers.get(
            "content-length", ""
        )  # Length announced by the server
        is_uncompressed = not response.headers.get(
            "content-encoding"
        )  # Length is comparable only without compression
        if (
            declared_length.isdigit()
            and is_uncompressed
            and int(declared_length) != len(body)
        ):  # Truncated body
            raise TemporaryDocumentError(
                f"Incomplete PDF body for {response.url}: expected {declared_length}, got {len(body)}"
            )  # Retry later
        logger.debug(
            "PDF validation passed: response body of %s from %s",
            format_bytes(len(body)),
            response.url,
        )  # Log it
        return InspectionResult(True, response.url, body)  # Valid PDF
    return None  # No response qualified


def locate_pdf_document(
    downloads: list[Download], responses: list[Response]
) -> InspectionResult | None:  # Try both sources
    return extract_pdf_from_downloads(
        downloads, responses
    ) or extract_pdf_from_responses(
        responses
    )  # Downloads first


def fetch_embedded_pdf_document(
    browser_context: BrowserContext, page: Page
) -> InspectionResult | None:  # Last resort request
    try:  # Page may be closed
        embedded_sources = page.eval_on_selector_all(  # Collect embedded viewer sources
            "embed[src], iframe[src], object[data]",  # Elements that can host a PDF viewer
            "elements => elements.map(element => element.getAttribute('src') || element.getAttribute('data'))",  # Read their targets
        )  # End of eval_on_selector_all
    except PlaywrightError:  # Page unavailable
        return None  # Nothing to fetch
    for embedded_source in embedded_sources:  # Check each source
        absolute_url = urljoin(page.url, embedded_source or "")  # Make it absolute
        if (
            not urlparse(absolute_url).path.lower().endswith(".pdf")
        ):  # Only PDF looking sources
            continue  # Skip the rest
        logger.debug(
            "A separate request is genuinely needed for embedded PDF %s", absolute_url
        )  # Explain why
        response = browser_context.request.get(
            absolute_url, timeout=REQUEST_TIMEOUT_MILLISECONDS
        )  # Reuses the browser session
        logger.debug(
            "Embedded PDF response: status=%s content-type=%s",
            response.status,
            response.headers.get("content-type"),
        )  # Log it
        body = response.body() if response.ok else b""  # Read only successful responses
        if body and has_pdf_signature(body):  # Valid PDF
            return InspectionResult(True, response.url, body)  # Done
    return None  # Nothing usable found


def inspect_document(
    browser_context: BrowserContext,
    connection,
    document_url: str,
    document_title: str,
    page_number: int,
) -> InspectionResult:  # Visit one document
    observed_responses: list[Response] = []  # Every response seen while inspecting
    observed_downloads: list[Download] = []  # Every download seen while inspecting
    popup_pages: list[Page] = []  # Extra tabs opened by the document
    opened_page_count = 0  # How many extra tabs opened

    def attach_event_listeners(
        target_page: Page,
    ) -> None:  # Record responses and downloads for a page
        target_page.on(
            "response",
            lambda observed_response: observed_responses.append(observed_response),
        )  # Collect responses
        target_page.on(
            "download",
            lambda observed_download: observed_downloads.append(observed_download),
        )  # Collect downloads

    def handle_new_browser_page(
        new_page: Page,
    ) -> None:  # Called when the document opens a new tab
        nonlocal opened_page_count  # Modify the counter of the enclosing function
        opened_page_count += 1  # Count the tab
        logger.debug(
            "Document opened browser page number %d: %s",
            opened_page_count,
            new_page.url or "(blank)",
        )  # Log it
        popup_pages.append(new_page)  # Remember it for cleanup and inspection
        attach_event_listeners(new_page)  # Record its traffic too

    skipped_existing_files: list[tuple[str, str]] = (
        []
    )  # (PDF URL, filename) pairs whose download was cancelled

    def skip_requests_for_existing_files(
        route,
    ) -> None:  # Called for every .pdf request, including redirect targets
        request_url = route.request.url  # The PDF URL about to be fetched
        existing_filename = find_existing_local_filename(
            connection, request_url, document_url
        )  # Already on disk?
        if existing_filename is None:  # Not downloaded yet
            route.continue_()  # Let the browser fetch it
            return  # Nothing more to do
        logger.info(
            "File already exists as %s; cancelling download of %s",
            existing_filename,
            request_url,
        )  # Report it
        skipped_existing_files.append(
            (request_url, existing_filename)
        )  # Remember what was skipped
        route.abort()  # Cancel the request before any PDF bytes are transferred

    document_page = browser_context.new_page()  # Dedicated tab for this document
    document_page.route(
        re.compile(r"\.pdf(\?.*)?$", re.IGNORECASE), skip_requests_for_existing_files
    )  # Intercept only PDF URLs
    attach_event_listeners(document_page)  # Record its traffic
    browser_context.on("page", handle_new_browser_page)  # Watch for popups
    try:  # Always close pages afterwards
        logger.debug(
            "Navigating to %s (page %d, title: %s)",
            document_url,
            page_number,
            document_title,
        )  # Log it
        navigation_response = None  # Stays None when the navigation becomes a download
        try:  # Navigation can fail in several ways
            navigation_response = document_page.goto(
                document_url,
                wait_until="domcontentloaded",
                timeout=NAVIGATION_TIMEOUT_MILLISECONDS,
            )  # Follows redirects
        except PlaywrightTimeoutError as error:  # Took too long
            raise TemporaryDocumentError(
                f"Navigation timed out for {document_url}"
            ) from error  # Retry later
        except PlaywrightError as error:  # Other navigation problems
            if is_browser_crash(error):  # The browser itself died
                raise  # Let the caller restart it
            if (
                skipped_existing_files
            ):  # We aborted the request on purpose because the file exists
                logger.debug(
                    "Navigation aborted deliberately; the PDF already exists locally"
                )  # Not an error
            elif "Download is starting" in str(error) or "ERR_ABORTED" in str(
                error
            ):  # Normal for PDFs in headless mode
                logger.debug(
                    "Navigation turned into a browser download for %s", document_url
                )  # Log it
                if not observed_downloads:  # Event has not arrived yet
                    try:  # Wait for it
                        document_page.wait_for_event(
                            "download", timeout=DOWNLOAD_EVENT_TIMEOUT_MILLISECONDS
                        )  # Event based wait
                    except PlaywrightTimeoutError:  # Never arrived
                        logger.warning(
                            "Download event never arrived for %s", document_url
                        )  # Report it
            else:  # A genuine navigation failure
                raise TemporaryDocumentError(
                    f"Navigation failed for {document_url}: {error}"
                ) from error  # Retry later

        if skipped_existing_files:  # The PDF is already on disk
            skipped_url, skipped_filename = skipped_existing_files[
                -1
            ]  # The final cancelled PDF request
            return InspectionResult(
                True, skipped_url, None, skipped_filename
            )  # Report it without any content

        if navigation_response is not None:  # An HTTP response was returned
            logger.debug(
                "HTTP %s for %s; headers: %s",
                navigation_response.status,
                navigation_response.url,
                summarize_headers(navigation_response),
            )  # Status and headers
            log_redirect_chain(navigation_response)  # Show redirects
            logger.debug(
                "Final resolved document URL: %s", navigation_response.url
            )  # Final URL
            response_status = navigation_response.status  # Numeric status
            if response_status >= 500 or response_status in (
                408,
                429,
            ):  # Server side or throttling problems
                raise TemporaryDocumentError(
                    f"HTTP {response_status} for {navigation_response.url}"
                )  # Retry later
            if response_status >= 400:  # Client errors
                raise PermanentDocumentError(
                    f"HTTP {response_status} for {navigation_response.url}"
                )  # Do not retry

        if (
            not observed_downloads
        ):  # Pages that did not become downloads need to finish loading
            try:  # Waiting can time out
                document_page.wait_for_load_state(
                    "load", timeout=LOAD_STATE_TIMEOUT_MILLISECONDS
                )  # Event based wait
            except PlaywrightTimeoutError:  # Slow page
                logger.debug(
                    "Load state timeout for %s; inspecting what was observed",
                    document_url,
                )  # Carry on

        inspection_result = locate_pdf_document(
            observed_downloads, observed_responses
        )  # First detection attempt

        if (
            inspection_result is None and popup_pages
        ):  # The PDF may have opened in a new tab
            for popup_page in list(popup_pages):  # Check each popup
                with contextlib.suppress(
                    PlaywrightError
                ):  # Popup may already be closed
                    popup_page.wait_for_load_state(
                        "domcontentloaded", timeout=LOAD_STATE_TIMEOUT_MILLISECONDS
                    )  # Let it load
                if not observed_downloads:  # No download yet
                    with contextlib.suppress(PlaywrightError):  # Timeout is acceptable
                        popup_page.wait_for_event(
                            "download", timeout=POPUP_DOWNLOAD_TIMEOUT_MILLISECONDS
                        )  # Short wait
            inspection_result = locate_pdf_document(
                observed_downloads, observed_responses
            )  # Second detection attempt

        if inspection_result is None and not observed_downloads:  # Still nothing
            inspection_result = fetch_embedded_pdf_document(
                browser_context, document_page
            )  # Embedded viewer fallback

        if inspection_result is None:  # Definitely not a PDF
            logger.info("Not a PDF: %s", document_url)  # Report it
            return InspectionResult(False)  # Record as not_pdf
        logger.info(
            "PDF identified: %s -> %s", document_url, inspection_result.resolved_url
        )  # Report it
        return inspection_result  # Hand back the PDF
    finally:  # Always runs
        browser_context.remove_listener(
            "page", handle_new_browser_page
        )  # Stop watching for popups
        for page_to_close in [document_page, *popup_pages]:  # Close every tab we opened
            with contextlib.suppress(PlaywrightError):  # Already closed is fine
                page_to_close.close()  # Close the tab


# ---------------------------------------------------------------------------
# Saving and per document processing
# ---------------------------------------------------------------------------


def save_pdf_document(
    connection,
    document_url: str,
    inspection_result: InspectionResult,
    statistics: ScrapeStatistics,
) -> None:  # Persist a PDF
    pdf_content = inspection_result.content  # PDF bytes
    assert (
        inspection_result.resolved_url is not None and pdf_content is not None
    ), "A PDF result must contain a URL and content"  # Sanity check
    resolved_pdf_url = canonicalize_pdf_url(
        inspection_result.resolved_url
    )  # Final PDF URL in canonical form
    update_document_record(
        connection,
        document_url,
        status=STATUS_DOWNLOADING,
        resolved_pdf_url=resolved_pdf_url,
    )  # Mark progress

    duplicate_record = find_downloaded_record_by_resolved_url(
        connection, resolved_pdf_url, document_url
    )  # Same PDF already saved?
    if duplicate_record is not None:  # Yes
        logger.info(
            "Duplicate PDF URL %s already saved as %s; reusing it",
            resolved_pdf_url,
            duplicate_record["filename"],
        )  # Report it
        statistics.duplicate_pdf_urls += 1  # Count it
        update_document_record(
            connection,
            document_url,
            status=STATUS_DOWNLOADED,
            filename=duplicate_record["filename"],
            file_size=duplicate_record["file_size"],
        )  # Point at the existing file
        return  # Nothing to write

    identical_filename = find_identical_file_in_directory(
        pdf_content
    )  # Same bytes already saved under any name?
    if identical_filename is not None:  # Yes
        logger.info(
            "Identical PDF already saved as %s; reusing it instead of saving a copy",
            identical_filename,
        )  # Report it
        statistics.existing_files_skipped += 1  # Count it
        update_document_record(
            connection,
            document_url,
            status=STATUS_DOWNLOADED,
            filename=identical_filename,
            file_size=len(pdf_content),
        )  # Point at the existing file
        return  # Nothing to write

    candidate_filename = build_filename_from_pdf_url(
        resolved_pdf_url, document_url
    )  # Name from the final URL
    filename = choose_destination_filename(
        connection, candidate_filename, resolved_pdf_url
    )  # Resolve collisions deterministically
    destination = PDF_DIRECTORY / filename  # Full destination path
    logger.debug(
        "Downloading %s (%s) to %s",
        resolved_pdf_url,
        format_bytes(len(pdf_content)),
        destination,
    )  # Log it
    write_pdf_atomically(pdf_content, destination)  # Safe write
    statistics.pdfs_downloaded += 1  # Count it
    statistics.downloaded_bytes += len(pdf_content)  # Add its size
    file_size = destination.stat().st_size  # Size on disk
    update_document_record(
        connection,
        document_url,
        status=STATUS_DOWNLOADED,
        filename=filename,
        file_size=file_size,
    )  # Mark success
    logger.info("Saved %s (%s)", filename, format_bytes(file_size))  # Report it


def mark_document_failed(
    connection, document_url: str, reason: str, statistics: ScrapeStatistics
) -> None:  # Record a failure
    statistics.failed_downloads += 1  # Count it
    logger.error(
        "Marking document as failed: %s (%s)", document_url, reason
    )  # Report it
    with contextlib.suppress(
        sqlite3.Error
    ):  # Database problems must not hide the original failure
        update_document_record(
            connection, document_url, status=STATUS_FAILED
        )  # Retry on the next run


def process_document(
    browser_context,
    connection,
    document_url: str,
    document_title: str,
    page_number: int,
    statistics: ScrapeStatistics,
) -> None:  # One document end to end
    inspection_result = None  # Filled after a successful inspection
    for attempt_number in range(1, MAXIMUM_DOCUMENT_ATTEMPTS + 1):  # Limited retries
        try:  # Inspection may fail
            inspection_result = inspect_document(
                browser_context, connection, document_url, document_title, page_number
            )  # Visit the document
            break  # Success, stop retrying
        except TemporaryDocumentError as error:  # Worth retrying
            logger.warning(
                "Temporary failure (attempt %d/%d) on page %d for %s [%s]: %s",
                attempt_number,
                MAXIMUM_DOCUMENT_ATTEMPTS,
                page_number,
                document_url,
                document_title,
                error,
            )  # Report it
            if attempt_number == MAXIMUM_DOCUMENT_ATTEMPTS:  # Out of attempts
                mark_document_failed(
                    connection, document_url, "retries exhausted", statistics
                )  # Record it
                return  # Give up on this document
            time.sleep(
                RETRY_BACKOFF_SECONDS[
                    min(attempt_number - 1, len(RETRY_BACKOFF_SECONDS) - 1)
                ]
            )  # Back off before retrying
        except PermanentDocumentError as error:  # Not worth retrying
            logger.error(
                "Permanent failure on page %d for %s [%s]: %s",
                page_number,
                document_url,
                document_title,
                error,
            )  # Report it
            mark_document_failed(
                connection, document_url, str(error), statistics
            )  # Record it
            return  # Give up on this document

    if not inspection_result.is_pdf:  # Not a PDF
        statistics.non_pdf_documents += 1  # Count it
        update_document_record(
            connection, document_url, status=STATUS_NOT_PDF
        )  # Never visit it again
        return  # Done

    statistics.pdfs_identified += 1  # Count it
    if (
        inspection_result.existing_filename is not None
    ):  # The file was already on disk, so nothing was downloaded
        existing_path = (
            PDF_DIRECTORY / inspection_result.existing_filename
        )  # Where the file lives
        update_document_record(
            connection,
            document_url,
            status=STATUS_DOWNLOADED,
            resolved_pdf_url=canonicalize_pdf_url(inspection_result.resolved_url),
            filename=inspection_result.existing_filename,
            file_size=existing_path.stat().st_size,
        )  # Record it
        statistics.existing_files_skipped += 1  # Count it
        logger.info(
            "Skipped download; file already exists: %s",
            inspection_result.existing_filename,
        )  # Report it
        return  # Done with this document
    try:  # Saving may fail
        save_pdf_document(
            connection, document_url, inspection_result, statistics
        )  # Write the PDF
    except (OSError, sqlite3.Error) as error:  # Filesystem or database problem
        logger.exception(
            "Saving failed on page %d for %s (resolved: %s) [%s]: %s",
            page_number,
            document_url,
            inspection_result.resolved_url,
            document_title,
            error,
        )  # Report it
        mark_document_failed(
            connection, document_url, f"save error: {error}", statistics
        )  # Record it
    finally:  # Runs either way
        del inspection_result  # Release the PDF bytes from memory


# ---------------------------------------------------------------------------
# Listing page: configuration, link extraction and pagination
# ---------------------------------------------------------------------------


def resolve_link_selector(
    listing_page: Page,
) -> str:  # Choose which selector finds the links
    if listing_page.locator(PRIMARY_LINK_SELECTOR).count() > 0:  # Table links exist
        return PRIMARY_LINK_SELECTOR  # Preferred selector
    logger.warning(
        "No links matched '%s'; falling back to '%s'",
        PRIMARY_LINK_SELECTOR,
        FALLBACK_LINK_SELECTOR,
    )  # Report it
    return FALLBACK_LINK_SELECTOR  # Broader selector


def dismiss_cookie_consent_overlay(
    page: Page,
) -> None:  # Make sure nothing covers the pagination buttons
    if (
        page.locator(COOKIE_BANNER_CONTAINER_SELECTOR).count() == 0
    ):  # No overlay present
        return  # Nothing to do
    for button_selector in COOKIE_BANNER_BUTTON_SELECTORS:  # Try the polite way first
        banner_button = page.locator(button_selector).first  # First matching button
        try:  # Clicking can fail if the button is hidden or covered
            if (
                banner_button.count() > 0 and banner_button.is_visible()
            ):  # Only visible buttons
                banner_button.click(
                    timeout=COOKIE_BANNER_CLICK_TIMEOUT_MILLISECONDS
                )  # Close the banner
                logger.debug("Closed cookie banner using %s", button_selector)  # Log it
                break  # One click is enough
        except PlaywrightError as error:  # Button could not be clicked
            logger.debug(
                "Cookie banner button %s failed: %s",
                button_selector,
                str(error).splitlines()[0],
            )  # Log the first line only
    page.evaluate(
        COOKIE_BANNER_REMOVAL_SCRIPT
    )  # Guarantee the overlay and dark filter are gone
    logger.debug("Cookie consent overlay removed from the page")  # Log it


def navigate_to_library(listing_page: Page) -> None:  # Open the literature library
    logger.debug("Navigating to %s", LIBRARY_URL)  # Log it
    listing_page.goto(
        LIBRARY_URL,
        wait_until="domcontentloaded",
        timeout=NAVIGATION_TIMEOUT_MILLISECONDS,
    )  # Load the page
    listing_page.wait_for_selector(
        f"{PRIMARY_LINK_SELECTOR}, {FALLBACK_LINK_SELECTOR}",
        timeout=ELEMENT_TIMEOUT_MILLISECONDS,
    )  # Wait for the table
    dismiss_cookie_consent_overlay(
        listing_page
    )  # Clear the consent banner before interacting
    logger.debug("Library page loaded; literature table is available")  # Log it


def read_pagination_information(
    listing_page: Page,
) -> PaginationInformation:  # Parse the entries text
    try:  # Reading can time out
        body_text = listing_page.inner_text(
            "body", timeout=ELEMENT_TIMEOUT_MILLISECONDS
        )  # Visible page text
    except PlaywrightTimeoutError as error:  # Page not responding
        raise UnexpectedPaginationError(
            "Timed out reading page text"
        ) from error  # Report it
    pattern_match = PAGINATION_INFORMATION_PATTERN.search(
        body_text
    )  # Find "Showing X to Y of Z entries"
    if pattern_match is None:  # Not displayed
        raise UnexpectedPaginationError(
            "'Showing X to Y of Z entries' text not found"
        )  # Report it
    first_entry, last_entry, total_entries = (
        int(number.replace(",", "")) for number in pattern_match.groups()
    )  # Parse numbers
    return PaginationInformation(
        first_entry, last_entry, total_entries, pattern_match.group(0)
    )  # Bundle them


def set_rows_per_page(listing_page: Page) -> None:  # Select 100 rows per page
    listing_page.wait_for_selector(
        ROWS_PER_PAGE_SELECTOR, timeout=ELEMENT_TIMEOUT_MILLISECONDS
    )  # Wait for the dropdown
    logger.debug(
        "Rows per page before change: %s",
        listing_page.input_value(ROWS_PER_PAGE_SELECTOR),
    )  # Log it
    listing_page.select_option(
        ROWS_PER_PAGE_SELECTOR, value=ROWS_PER_PAGE_VALUE
    )  # Pick 100
    try:  # Wait for the table to update
        listing_page.wait_for_function(
            PAGE_SIZE_READY_SCRIPT,
            arg=int(ROWS_PER_PAGE_VALUE),
            timeout=PAGE_UPDATE_TIMEOUT_MILLISECONDS,
        )  # Event based wait
    except PlaywrightTimeoutError:  # Table did not confirm
        logger.warning(
            "Table did not report the expected row count after changing page size"
        )  # Carry on
    pagination_information = read_pagination_information(
        listing_page
    )  # Current numbers
    logger.info(
        "Selected page size: %s; website reports %d total entries (%s)",
        listing_page.input_value(ROWS_PER_PAGE_SELECTOR),
        pagination_information.total_entries,
        pagination_information.displayed_text,
    )  # Log it


def iterate_document_links(
    listing_page: Page, page_number: int
):  # Yield unique document links
    link_selector = resolve_link_selector(listing_page)  # Pick the selector
    raw_links = listing_page.eval_on_selector_all(
        link_selector, DOCUMENT_LINK_EXTRACTION_SCRIPT
    )  # Read href and title pairs
    seen_urls = set()  # URLs already yielded on this page
    for hyperlink_reference, link_title in raw_links:  # Each anchor
        if not hyperlink_reference:  # Anchor without a target
            continue  # Skip it
        absolute_url = urljoin(
            BASE_URL, hyperlink_reference.strip()
        )  # Make it absolute
        parsed_url = urlparse(absolute_url)  # Split into parts
        is_vishay_document = (  # Only Vishay document links qualify
            parsed_url.scheme in ("http", "https")  # Web link
            and parsed_url.netloc.endswith("vishay.com")  # On Vishay's domain
            and parsed_url.path.startswith("/doc")  # Document path
        )  # End of the checks
        if not is_vishay_document:  # Navigation or unrelated link
            logger.debug("Ignoring non-document link: %s", absolute_url)  # Log it
            continue  # Skip it
        if absolute_url in seen_urls:  # Repeated on this page
            logger.debug(
                "Duplicate link on page %d ignored: %s", page_number, absolute_url
            )  # Log it
            continue  # Skip it
        seen_urls.add(absolute_url)  # Remember it
        yield absolute_url, link_title or "(untitled)"  # Hand it to the caller


def extract_document_links(
    listing_page: Page, page_number: int
) -> list[tuple[str, str]]:  # Collect and log links
    document_links = list(
        iterate_document_links(listing_page, page_number)
    )  # Materialize the generator
    logger.debug(
        "Document links discovered on page %d: %d", page_number, len(document_links)
    )  # Log the count
    for document_url, document_title in document_links:  # Each link
        logger.debug(
            "Discovered document URL: %s | %s", document_url, document_title
        )  # Log it
    return document_links  # Unique links in page order


def locate_next_button(listing_page: Page):  # Find the Next button
    next_button = listing_page.locator(NEXT_BUTTON_SELECTOR)  # By stable id prefix
    if next_button.count() == 0:  # Not found
        next_button = listing_page.get_by_role(
            "button", name=re.compile(r"Next", re.IGNORECASE)
        )  # By visible label
    return next_button.first if next_button.count() > 0 else None  # None when absent


def go_to_next_page(
    listing_page: Page,
    next_button,
    previous_pagination_information: PaginationInformation,
    page_number: int,
) -> None:  # Click Next and verify
    link_selector = resolve_link_selector(listing_page)  # Pick the selector
    previous_first_reference = listing_page.eval_on_selector_all(
        link_selector,
        "elements => elements.length ? elements[0].getAttribute('href') : null",
    )  # First link before clicking
    logger.debug("Clicking Next to leave page %d", page_number)  # Log it
    dismiss_cookie_consent_overlay(
        listing_page
    )  # The banner can reappear, so check every time
    try:  # A normal click can still be blocked
        next_button.click(timeout=ELEMENT_TIMEOUT_MILLISECONDS)  # Click Next
    except PlaywrightTimeoutError:  # Something still intercepts pointer events
        logger.warning(
            "Normal click on Next timed out on page %d; dispatching the click event instead",
            page_number,
        )  # Report it
        dismiss_cookie_consent_overlay(
            listing_page
        )  # Try clearing the overlay once more
        next_button.dispatch_event("click")  # Fire the click directly on the button
    try:  # Wait for the table to change
        listing_page.wait_for_function(
            PAGE_CHANGED_SCRIPT,
            arg=previous_pagination_information.displayed_text,
            timeout=PAGE_UPDATE_TIMEOUT_MILLISECONDS,
        )  # Pagination text changed
        if previous_first_reference:  # There was a link to compare
            listing_page.wait_for_function(
                FIRST_LINK_CHANGED_SCRIPT,
                arg=[link_selector, previous_first_reference],
                timeout=PAGE_UPDATE_TIMEOUT_MILLISECONDS,
            )  # Rows changed
    except PlaywrightTimeoutError as error:  # Table never changed
        raise UnexpectedPaginationError(
            f"Table content did not change after clicking Next on page {page_number}"
        ) from error  # Avoid looping forever


def process_current_page_documents(
    listing_page,
    browser,
    browser_context,
    connection,
    page_number: int,
    statistics: ScrapeStatistics,
) -> None:  # Handle one table page
    document_links = extract_document_links(listing_page, page_number)  # Find the links
    if not document_links:  # Nothing found
        logger.warning(
            "No document links found on page %d; continuing to the next page",
            page_number,
        )  # Never stop here

    already_processed_urls = {
        document_url
        for document_url, _ in document_links
        if is_document_already_processed(connection, document_url)
    }  # Check SQLite first
    insert_discovered_documents(
        connection, [document_url for document_url, _ in document_links]
    )  # Register new URLs

    for link_index, (document_url, document_title) in enumerate(
        document_links, start=1
    ):  # Each document in order
        statistics.unique_document_urls.add(document_url)  # Track distinct URLs
        if document_url in already_processed_urls:  # Previously handled
            logger.info(
                "Skipping previously processed URL (%d/%d): %s",
                link_index,
                len(document_links),
                document_url,
            )  # Report it
            statistics.skipped_already_processed += 1  # Count it
            continue  # Do not navigate to it
        if not browser.is_connected():  # Browser died
            raise BrowserCrashedError("Browser disconnected")  # Trigger a restart
        logger.info(
            "Processing document %d/%d on page %d: %s",
            link_index,
            len(document_links),
            page_number,
            document_title,
        )  # Report it
        try:  # One failure must never stop the run
            process_document(
                browser_context,
                connection,
                document_url,
                document_title,
                page_number,
                statistics,
            )  # Do the work
        except BrowserCrashedError:  # Restart requested
            raise  # Propagate
        except PlaywrightError as error:  # Browser level problem
            if is_browser_crash(error):  # The browser itself died
                raise BrowserCrashedError(str(error)) from error  # Trigger a restart
            logger.exception(
                "Unexpected browser error on page %d for %s: %s",
                page_number,
                document_url,
                error,
            )  # Report it
            mark_document_failed(
                connection, document_url, f"browser error: {error}", statistics
            )  # Record it
        except Exception as error:  # Anything else
            logger.exception(
                "Unexpected error on page %d for %s [%s]: %s",
                page_number,
                document_url,
                document_title,
                error,
            )  # Report it
            mark_document_failed(
                connection, document_url, f"unexpected error: {error}", statistics
            )  # Record it


def process_pagination(
    listing_page,
    browser,
    browser_context,
    connection,
    statistics: ScrapeStatistics,
    resume_page: int,
) -> None:  # Walk every page
    page_number = 1  # Pagination starts at page one
    while True:  # Until the Next button is disabled
        pagination_information = read_pagination_information(
            listing_page
        )  # Current numbers
        if page_number < resume_page:  # Resuming after a crash
            logger.debug(
                "Fast-forwarding past page %d (resuming at page %d)",
                page_number,
                resume_page,
            )  # Log it
        else:  # Normal processing
            statistics.current_page = page_number  # Remember where we are
            logger.debug("Current page: %d", page_number)  # Log it
            logger.debug(
                "Showing %d to %d of %d entries",
                pagination_information.first_entry,
                pagination_information.last_entry,
                pagination_information.total_entries,
            )  # Log it
            logger.debug(
                "Entries per page: %d", pagination_information.entries_on_page
            )  # Log it
            logger.debug(
                "Remaining entries after this page: %d",
                pagination_information.remaining_entries,
            )  # Log it
            process_current_page_documents(
                listing_page,
                browser,
                browser_context,
                connection,
                page_number,
                statistics,
            )  # Process every document
            if (
                page_number > statistics.last_completed_page
            ):  # First completion of this page
                statistics.last_completed_page = page_number  # Remember it
                statistics.pages_processed += 1  # Count the page
                statistics.entries_encountered += (
                    pagination_information.entries_on_page
                )  # Count its entries
            logger.info(
                "Finished page %d (%d/%d entries covered)",
                page_number,
                pagination_information.last_entry,
                pagination_information.total_entries,
            )  # Report it

        next_button = locate_next_button(listing_page)  # Find Next
        if next_button is None:  # Missing
            logger.warning(
                "Next button not found on page %d; treating it as the last page",
                page_number,
            )  # Report it
            break  # Stop paginating
        if next_button.is_disabled():  # Last page
            logger.info(
                "Next button is disabled on page %d: last page reached", page_number
            )  # Report it
            break  # Stop paginating
        go_to_next_page(
            listing_page, next_button, pagination_information, page_number
        )  # Move forward and verify
        page_number += 1  # Track the new page


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


def run_crawl_session(
    connection, statistics: ScrapeStatistics, resume_page: int
) -> None:  # One browser lifetime
    logger.debug(
        "Starting Playwright and launching Chromium (headless=%s, resume page=%d)",
        BROWSER_HEADLESS_MODE_ENABLED,
        resume_page,
    )  # Log it
    with sync_playwright() as playwright:  # Start Playwright
        browser: Browser = playwright.chromium.launch(
            headless=BROWSER_HEADLESS_MODE_ENABLED
        )  # Launch the browser
        logger.debug("Browser launched: Chromium %s", browser.version)  # Log it
        try:  # Always shut the browser down
            browser_context = browser.new_context(
                user_agent=BROWSER_USER_AGENT, accept_downloads=True, locale="en-US"
            )  # Shared session
            listing_page = browser_context.new_page()  # Tab for the listing table
            navigate_to_library(listing_page)  # Open the library
            set_rows_per_page(listing_page)  # Select 100 rows
            process_pagination(
                listing_page,
                browser,
                browser_context,
                connection,
                statistics,
                resume_page,
            )  # Walk all pages
        except PlaywrightError as error:  # Browser level failure
            if (
                is_browser_crash(error) or not browser.is_connected()
            ):  # The browser is gone
                raise BrowserCrashedError(str(error)) from error  # Request a restart
            raise  # Anything else propagates unchanged
        finally:  # Always runs
            logger.debug("Shutting down browser")  # Log it
            with contextlib.suppress(Exception):  # Closing a dead browser may fail
                browser.close()  # Close it
            logger.debug("Browser shut down")  # Log it


def run_crawl_with_browser_recovery(
    connection, statistics: ScrapeStatistics
) -> bool:  # Restart after crashes
    while True:  # Until finished or out of restarts
        try:  # Run one session
            run_crawl_session(
                connection, statistics, resume_page=statistics.current_page
            )  # Resume where we were
            return True  # Finished normally
        except BrowserCrashedError as error:  # The browser died
            statistics.browser_restarts += 1  # Count the restart
            logger.error(
                "Browser crashed on page %d (restart %d/%d): %s",
                statistics.current_page,
                statistics.browser_restarts,
                MAXIMUM_BROWSER_RESTARTS,
                error,
            )  # Report it
            if (
                statistics.browser_restarts > MAXIMUM_BROWSER_RESTARTS
            ):  # Too many crashes
                logger.error(
                    "Too many browser crashes; giving up. Re-run the script to resume."
                )  # Report it
                return False  # Stop


def print_summary(
    statistics: ScrapeStatistics, completed: bool
) -> None:  # Final console report
    database_size = (
        DATABASE_PATH.stat().st_size if DATABASE_PATH.exists() else 0
    )  # Final database size
    maintenance_text = (
        ", ".join(statistics.maintenance_operations)
        if statistics.maintenance_operations
        else "not performed"
    )  # Maintenance performed
    summary_lines = [  # Every line of the report
        "",  # Blank line before the report
        "=" * 70,  # Top border
        "SCRAPE SUMMARY"
        + ("" if completed else " (INCOMPLETE - re-run to resume)"),  # Title
        "=" * 70,  # Divider
        f"Pagination pages processed:          {statistics.pages_processed}",  # Pages
        f"Literature entries encountered:      {statistics.entries_encountered}",  # Entries
        f"Unique document URLs discovered:     {len(statistics.unique_document_urls)}",  # Unique URLs
        f"URLs skipped (already processed):    {statistics.skipped_already_processed}",  # Skipped
        f"URLs identified as PDFs:             {statistics.pdfs_identified}",  # PDFs
        f"Non-PDF documents:                   {statistics.non_pdf_documents}",  # Non PDFs
        f"PDFs successfully downloaded:        {statistics.pdfs_downloaded}",  # Downloads
        f"Existing files skipped:              {statistics.existing_files_skipped}",  # Existing files
        f"Duplicate PDF URLs detected:         {statistics.duplicate_pdf_urls}",  # Duplicates
        f"Failed downloads:                    {statistics.failed_downloads}",  # Failures
        f"Browser restarts:                    {statistics.browser_restarts}",  # Restarts
        f"Downloaded storage size:             {format_bytes(statistics.downloaded_bytes)}",  # Downloaded bytes
        f"Final SQLite database size:          {format_bytes(database_size)}",  # Database size
        f"PDF directory:                       {PDF_DIRECTORY}",  # PDF location
        f"SQLite database:                     {DATABASE_PATH}",  # Database location
        f"Database maintenance:                {maintenance_text}",  # Maintenance
        "=" * 70,  # Bottom border
    ]  # End of the report lines
    print("\n".join(summary_lines))  # Print the report


def run_scraper() -> int:  # Program entry logic
    configure_logging()  # Console logging
    install_signal_handlers()  # Graceful termination
    PDF_DIRECTORY.mkdir(parents=True, exist_ok=True)  # Create the PDF folder
    remove_stale_partial_downloads()  # Clean interrupted temp files

    connection = initialize_database()  # Open the database
    statistics = ScrapeStatistics()  # Fresh counters
    completed = False  # Set True only after a full crawl
    try:  # Guarantee cleanup
        completed = run_crawl_with_browser_recovery(
            connection, statistics
        )  # Do the crawl
    except KeyboardInterrupt:  # Ctrl+C or SIGTERM
        logger.warning(
            "Interrupted; completed downloads and records are preserved. Re-run to resume."
        )  # Report it
    except UnexpectedPaginationError as error:  # Pagination misbehaved
        logger.error(
            "Pagination stopped unexpectedly on page %d: %s",
            statistics.current_page,
            error,
        )  # Report it
    except Exception as error:  # Anything unforeseen
        logger.exception("Fatal error: %s", error)  # Report it
    finally:  # Always runs
        try:  # Maintenance may fail
            if completed:  # Only after a successful crawl
                perform_database_maintenance(
                    connection, statistics
                )  # Optimize and vacuum
        except sqlite3.Error as error:  # Database problem
            logger.error("Database maintenance failed: %s", error)  # Report it
        finally:  # Always close the connection
            connection.close()  # Close the database
            logger.debug("Database connection closed")  # Log it
        print_summary(statistics, completed)  # Final report
    return 0 if completed else 1  # Exit code


if __name__ == "__main__":  # Only when executed directly
    sys.exit(run_scraper())  # Run and exit with the result code
