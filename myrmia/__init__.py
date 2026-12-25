"""Myrmia coordinates agents, checks their work and merges summaries of long inputs."""

__version__ = "0.1.0"

from .content import ContentTree
from .content_lookup import ContentLookup
from .content_reader import ContentReader, LocalChat
from .exact import extract_value, find_exact
from .expression import evaluate_expression
from .articles import select_articles
from .api import Client, Job, Run, LM_STUDIO, OLLAMA
from .delivery_choice import DeliveryQuestion
from .prompt import PromptError, ask
from .discovery import PassageIndex, Passage, Reading
from .documents import DocumentOptions
from .content_navigator import ContentNavigator
from .openjev import openjev_choice, openjev_status
from .routing import ConfidenceGate, Decision, DelegationPolicy, IntentClassifier, Route, Router
from .workers import WorkerRequest, WorkerResult

__all__ = [
    "Client",
    "ContentTree",
    "ContentLookup",
    "ContentReader",
    "ContentNavigator",
    "LocalChat",
    "DeliveryQuestion",
    "ConfidenceGate",
    "Decision",
    "DelegationPolicy",
    "IntentClassifier",
    "Route",
    "Router",
    "ask",
    "find_exact",
    "evaluate_expression",
    "extract_value",
    "openjev_choice",
    "openjev_status",
    "PromptError",
    "Job",
    "Run",
    "DocumentOptions",
    "select_articles",
    "PassageIndex",
    "Passage",
    "Reading",
    "WorkerRequest",
    "WorkerResult",
    "LM_STUDIO",
    "OLLAMA",
]
