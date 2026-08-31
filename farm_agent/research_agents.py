"""Offline research agents for source discovery and mechanism extraction.

These agents never run inside the Kaggriculture submission.  They use an
external JSON-capable language model during offline research and emit
versioned, auditable artifacts for the experiment loop.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote_plus
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET


SOURCE_SCHEMA = "research_source_v1"
MECHANISM_SCHEMA = "mechanism_card_v1"


@dataclass(frozen=True)
class SourceDocument:
    source_id: str
    source_type: str
    title: str
    url: str
    abstract: str
    metadata: dict[str, Any]


@dataclass(frozen=True)
class MechanismCard:
    mechanism_id: str
    name: str
    source_ids: tuple[str, ...]
    source_domain: str
    mechanism_claim: str
    target_layer: str
    target_mapping: str
    proposed_genes: tuple[str, ...]
    parameter_values: dict[str, tuple[Any, ...]]
    required_context: tuple[str, ...]
    expected_observations: tuple[str, ...]
    required_controls: tuple[str, ...]
    failure_conditions: tuple[str, ...]
    transfer_risk: float
    relevance_score: float
    requires_code_change: bool


class JsonLanguageModel(Protocol):
    def complete_json(self, *, system: str, task: str, payload: dict[str, Any]) -> dict[str, Any]: ...


class SearchBackend(Protocol):
    backend_id: str

    def search(self, query: str, *, limit: int) -> list[SourceDocument]: ...


class OpenAICompatibleJsonModel:
    """Small standard-library client for an OpenAI-compatible chat endpoint."""

    def __init__(self, *, base_url: str, api_key: str, model: str, timeout_seconds: int = 120) -> None:
        if not base_url or not api_key or not model:
            raise ValueError("base_url, api_key and model are required")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    def complete_json(self, *, system: str, task: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": f"{task}\n\nINPUT_JSON:\n{json.dumps(payload, ensure_ascii=False)}"},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
        }).encode("utf-8")
        request = Request(
            f"{self.base_url}/chat/completions",
            data=body,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=self.timeout_seconds) as response:
            result = json.loads(response.read().decode("utf-8"))
        content = result["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        if not isinstance(parsed, dict):
            raise ValueError("language model must return one JSON object")
        return parsed


class ArxivSearchBackend:
    backend_id = "arxiv"
    _ATOM = {"a": "http://www.w3.org/2005/Atom"}

    def search(self, query: str, *, limit: int) -> list[SourceDocument]:
        url = (
            "https://export.arxiv.org/api/query?"
            f"search_query=all:{quote_plus(query)}&start=0&max_results={int(limit)}&sortBy=relevance"
        )
        request = Request(url, headers={"User-Agent": "kaggriculture-research-agent/1.0"})
        with urlopen(request, timeout=30) as response:
            root = ET.fromstring(response.read())
        documents = []
        for entry in root.findall("a:entry", self._ATOM):
            source_url = (entry.findtext("a:id", default="", namespaces=self._ATOM) or "").strip()
            title = " ".join((entry.findtext("a:title", default="", namespaces=self._ATOM) or "").split())
            abstract = " ".join((entry.findtext("a:summary", default="", namespaces=self._ATOM) or "").split())
            source_id = hashlib.sha256(source_url.encode("utf-8")).hexdigest()[:16]
            documents.append(SourceDocument(
                source_id=source_id,
                source_type="paper",
                title=title,
                url=source_url,
                abstract=abstract,
                metadata={"backend": self.backend_id},
            ))
        return documents


class GitHubRepositorySearchBackend:
    """Retrieve repository-level evidence; source code is never copied automatically."""

    backend_id = "github_repositories"

    def __init__(self, token: str | None = None) -> None:
        self.token = token

    def search(self, query: str, *, limit: int) -> list[SourceDocument]:
        url = f"https://api.github.com/search/repositories?q={quote_plus(query)}&per_page={min(20, int(limit))}&sort=stars"
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "kaggriculture-research-agent/1.0",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = Request(url, headers=headers)
        with urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
        documents = []
        for item in payload.get("items", []):
            source_url = str(item["html_url"])
            documents.append(SourceDocument(
                source_id=hashlib.sha256(source_url.encode("utf-8")).hexdigest()[:16],
                source_type="repository",
                title=str(item["full_name"]),
                url=source_url,
                abstract=str(item.get("description") or ""),
                metadata={
                    "backend": self.backend_id,
                    "stars": int(item.get("stargazers_count", 0)),
                    "language": item.get("language"),
                    "license": (item.get("license") or {}).get("spdx_id"),
                },
            ))
        return documents


class JsonSourceBackend:
    """Search a local source bank containing SourceDocument-shaped JSON rows."""

    backend_id = "local_json"

    def __init__(self, path: Path) -> None:
        self.path = path

    def search(self, query: str, *, limit: int) -> list[SourceDocument]:
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        rows = payload["sources"] if isinstance(payload, dict) else payload
        terms = {term.lower() for term in query.split() if len(term) > 2}
        ranked = []
        for row in rows:
            text = f"{row.get('title', '')} {row.get('abstract', '')}".lower()
            score = sum(term in text for term in terms)
            ranked.append((score, SourceDocument(**row)))
        return [document for _, document in sorted(ranked, key=lambda item: item[0], reverse=True)[:limit]]


class SourceScoutAgent:
    """Use the current research state to plan queries, then retrieve evidence."""

    def __init__(self, model: JsonLanguageModel, backends: tuple[SearchBackend, ...]) -> None:
        if not backends:
            raise ValueError("at least one search backend is required")
        self.model = model
        self.backends = backends

    def run(self, research_state: dict[str, Any], *, query_count: int = 4, per_query: int = 5) -> dict[str, Any]:
        plan = self.model.complete_json(
            system=(
                "You are SourceScoutAgent. Plan precise research queries for an evolutionary optimization agent. "
                "Search for mechanisms, not code to copy. Return JSON with a queries list; each item has query, "
                "purpose, and target_layer (macro, execution, or both)."
            ),
            task="Generate a bounded query plan from the current evidence, negative-transfer memory, and next gate.",
            payload={"research_state": research_state, "query_count": query_count},
        )
        queries = plan.get("queries", [])[:query_count]
        if not queries:
            raise ValueError("SourceScoutAgent returned no queries")
        documents: dict[str, SourceDocument] = {}
        retrieval_errors = []
        for query in queries:
            text = str(query["query"])
            for backend in self.backends:
                try:
                    for document in backend.search(text, limit=per_query):
                        documents.setdefault(document.source_id, document)
                except Exception as exc:  # isolated backend failure is an artifact, not silent success
                    retrieval_errors.append({"backend": backend.backend_id, "query": text, "error": str(exc)})
        return {
            "schema": SOURCE_SCHEMA,
            "query_plan": queries,
            "sources": [asdict(document) for document in documents.values()],
            "retrieval_errors": retrieval_errors,
        }


class ResearchDirectorAgent:
    """Use experimental evidence to propose one *new research question*.

    The director does not select a submission policy, change code, or approve
    an experiment.  It only formulates a falsifiable question for the agenda;
    ``research_agenda`` performs novelty and dependency checks before that
    question can be researched.
    """

    def __init__(self, model: JsonLanguageModel) -> None:
        self.model = model

    def run(self, research_state: dict[str, Any]) -> dict[str, Any]:
        result = self.model.complete_json(
            system=(
                "You are ResearchDirectorAgent for a staged optimization-agent research program. "
                "Read completed target-domain evidence, negative transfers, active constraints, and existing agenda topics. "
                "Propose exactly one NEW, falsifiable next research question. Do not propose code, a final policy, or an experiment result. "
                "Return JSON with next_topic containing question, target_layer (macro, execution, or both), why_now, "
                "success_criterion, and evidence_needed. The question must be narrower than a broad request to improve the agent."
            ),
            task="Choose the most valuable unanswered research question that follows from the recorded evidence.",
            payload={"research_state": research_state},
        )
        proposal = result.get("next_topic")
        if not isinstance(proposal, dict):
            raise ValueError("ResearchDirectorAgent returned no next_topic object")
        required = ("question", "target_layer", "why_now", "success_criterion", "evidence_needed")
        missing = [key for key in required if not str(proposal.get(key, "")).strip()]
        if missing:
            raise ValueError(f"ResearchDirectorAgent proposal missing fields: {', '.join(missing)}")
        return {key: str(proposal[key]).strip() for key in required}


class MechanismExtractorAgent:
    """Translate retrieved evidence into falsifiable target-domain mechanisms."""

    def __init__(self, model: JsonLanguageModel) -> None:
        self.model = model

    def run(self, source_artifact: dict[str, Any], research_state: dict[str, Any]) -> dict[str, Any]:
        result = self.model.complete_json(
            system=(
                "You are MechanismExtractorAgent. Extract transferable mechanisms, never source code or fixed action tables. "
                "Every mechanism must cite source_ids, map to macro/execution/both, propose bounded genes and parameter_values, state controls, "
                "expected observations, failure conditions, transfer risk [0,1], relevance [0,1], and whether code changes are required."
            ),
            task="Produce JSON with a mechanism_cards list using only the supplied sources and research state.",
            payload={"sources": source_artifact["sources"], "research_state": research_state},
        )
        cards = tuple(_card_from_dict(row) for row in result.get("mechanism_cards", []))
        source_ids = {row["source_id"] for row in source_artifact["sources"]}
        negative_memory = set(research_state.get("negative_transfer_memory", []))
        for card in cards:
            validate_mechanism_card(card, available_source_ids=source_ids, negative_memory=negative_memory)
        return {"schema": MECHANISM_SCHEMA, "mechanism_cards": [asdict(card) for card in cards]}


def _card_from_dict(row: dict[str, Any]) -> MechanismCard:
    """Parse a model-produced mechanism card with narrow metadata fallbacks.

    ``source_domain`` is descriptive provenance metadata, rather than a
    validity condition for a proposed experiment.  Some OpenAI-compatible
    models omit it despite returning an otherwise valid card.  Keep that card
    auditable by recording ``unspecified`` instead of failing an entire
    research cycle.  Falsifiability, source IDs, bounded values, and scores
    remain mandatory and are checked by ``validate_mechanism_card``.
    """
    return MechanismCard(
        mechanism_id=str(row["mechanism_id"]), name=str(row["name"]),
        source_ids=tuple(row["source_ids"]),
        source_domain=str(row.get("source_domain") or "unspecified"),
        mechanism_claim=str(row["mechanism_claim"]), target_layer=str(row["target_layer"]),
        target_mapping=str(row["target_mapping"]), proposed_genes=tuple(row["proposed_genes"]),
        parameter_values={str(key): tuple(values) for key, values in row["parameter_values"].items()},
        required_context=tuple(row["required_context"]), expected_observations=tuple(row["expected_observations"]),
        required_controls=tuple(row["required_controls"]), failure_conditions=tuple(row["failure_conditions"]),
        transfer_risk=float(row["transfer_risk"]), relevance_score=float(row["relevance_score"]),
        requires_code_change=bool(row["requires_code_change"]),
    )


def validate_mechanism_card(card: MechanismCard, *, available_source_ids: set[str], negative_memory: set[str]) -> None:
    if card.target_layer not in {"macro", "execution", "both"}:
        raise ValueError(f"invalid target layer for {card.mechanism_id}")
    if not card.source_ids or not set(card.source_ids) <= available_source_ids:
        raise ValueError(f"unverifiable source ids for {card.mechanism_id}")
    if not 0.0 <= card.transfer_risk <= 1.0 or not 0.0 <= card.relevance_score <= 1.0:
        raise ValueError(f"scores must be in [0, 1] for {card.mechanism_id}")
    if not card.failure_conditions or not card.expected_observations or not card.required_controls:
        raise ValueError(f"mechanism {card.mechanism_id} is not falsifiable")
    if set(card.parameter_values) != set(card.proposed_genes) or any(not values for values in card.parameter_values.values()):
        raise ValueError(f"mechanism {card.mechanism_id} needs bounded values for every proposed gene")
    if card.mechanism_id in negative_memory:
        raise ValueError(f"mechanism {card.mechanism_id} is already in negative-transfer memory")
