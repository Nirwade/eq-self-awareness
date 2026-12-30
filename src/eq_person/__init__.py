"""Person model v1 (M11): evidence-backed claims about the person, in three layers."""

from .model import (
           Candidate,
           CandidateEvidence,
           CandidateStatus,
           Claim,
           ClaimStatus,
           EvidenceRow,
           HistoryRow,
           Layer,
           Polarity,
           SourceType,
           confidence,
)
from .patterns import confirmed_feelings
from .service import PersonModel

__all__ = ["Candidate", "CandidateEvidence", "CandidateStatus", "Claim", "ClaimStatus", "EvidenceRow", "HistoryRow", "Layer", "PersonModel", "Polarity", "SourceType",
           "confidence", "confirmed_feelings"]
