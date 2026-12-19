"""NetClaw communication analysis engine (issue #481). Standard library only."""

from .engine import analyze
from .model import (AnalysisResult, Budget, BudgetExhausted, Clarification, CommunicationRequest, EvidenceClass,
                    Scope, Verdict, normalize, parse_natural)

__all__ = ['analyze', 'normalize', 'parse_natural', 'AnalysisResult', 'Budget', 'BudgetExhausted', 'Clarification',
           'CommunicationRequest', 'EvidenceClass', 'Scope', 'Verdict']
