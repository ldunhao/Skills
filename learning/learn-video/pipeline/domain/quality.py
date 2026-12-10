"""Domain models for automated visual QA checks."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class IssueSeverity(str, Enum):
    """Distinguishes blocking QA failures from informational warnings."""

    BLOCKING = "blocking"
    WARNING = "warning"


@dataclass(frozen=True)
class FrameIssue:
    """Single detected visual anomaly during preview review."""

    severity: IssueSeverity
    message: str

    def is_blocking(self) -> bool:
        return self.severity == IssueSeverity.BLOCKING

    def format_line(self) -> str:
        marker = "✗" if self.is_blocking() else "!"
        return f"  {marker} {self.message}"


@dataclass(frozen=True)
class FrameIssues:
    """First-Class Collection of review findings."""

    entries: tuple[FrameIssue, ...]

    def has_blocking_failures(self) -> bool:
        return any(issue.is_blocking() for issue in self.entries)

    def merge(self, other: FrameIssues) -> FrameIssues:
        return FrameIssues(self.entries + other.entries)

    def format_lines(self) -> str:
        if not self.entries:
            return "  none"
        return "\n".join(issue.format_line() for issue in self.entries)


@dataclass(frozen=True)
class QualityReport:
    """Complete automated QA outcome with frame-strip output location."""

    issues: FrameIssues
    strips_directory: Path

    def passed(self) -> bool:
        return not self.issues.has_blocking_failures()

    def format_report(self) -> str:
        status = "✓ automatic checks passed" if self.passed() else "✗ REVIEW FAILED"
        return f"{status}\nFindings:\n{self.issues.format_lines()}\nStrips: {self.strips_directory}"
