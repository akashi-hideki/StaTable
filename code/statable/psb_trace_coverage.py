"""PowerSimBuilder IRQ Log & StaTable state-transition coverage analyzer."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

from statable.state_machine import StateMachine

_LINE_RE = re.compile(
    r"^\[t=\s*([0-9]+(?:\.[0-9]+)?)s?\]\s*\[([A-Z]+)\s*\]\s*(.+)$",
    re.IGNORECASE,
)
_STATE_RE = re.compile(r"^([^:]+):\s*(.+?)\s*->\s*(.+?)\s*$")
_IRQ_EVENT_RE = re.compile(r"(?:->|\[(?:LIVE|SCHED)\])\s*(?:\[SW\]\s*)?([A-Za-z0-9_]+):([A-Za-z0-9_]+)")


@dataclass
class PsbTraceEntry:
    """Single parsed line from PowerSimBuilder LivePlotMonitorForm IRQ Log."""

    time_s: float
    kind: str  # "STATE" | "IRQ"
    raw_label: str
    layer: str = ""
    from_state: str = ""
    to_state: str = ""
    event_name: str = ""


@dataclass
class TransitionCoverageReport:
    """Coverage summary comparing PowerSimBuilder trace against StaTable SMs."""

    total_transitions: int = 0
    covered_transitions: int = 0
    covered_list: List[str] = field(default_factory=list)
    uncovered_list: List[str] = field(default_factory=list)
    fired_events: List[str] = field(default_factory=list)
    unfired_events: List[str] = field(default_factory=list)
    unexpected_transitions: List[str] = field(default_factory=list)

    @property
    def coverage_percent(self) -> float:
        if self.total_transitions <= 0:
            return 100.0 if self.covered_transitions > 0 else 0.0
        return (self.covered_transitions / self.total_transitions) * 100.0


def parse_psb_irq_log(text: str) -> List[PsbTraceEntry]:
    """Parse pasted or saved PowerSimBuilder IRQ Log lines into structured entries."""
    entries: List[PsbTraceEntry] = []
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = _LINE_RE.match(line)
        if not m:
            continue
        t_val = float(m.group(1))
        kind = m.group(2).strip().upper()
        body = m.group(3).strip()
        entry = PsbTraceEntry(time_s=t_val, kind=kind, raw_label=body)
        if kind == "STATE":
            sm_m = _STATE_RE.match(body)
            if sm_m:
                entry.layer = sm_m.group(1).strip()
                entry.from_state = sm_m.group(2).strip()
                entry.to_state = sm_m.group(3).strip()
        elif kind == "IRQ":
            ev_m = _IRQ_EVENT_RE.search(body)
            if ev_m:
                entry.layer = ev_m.group(1).strip()
                entry.event_name = ev_m.group(2).strip()
        entries.append(entry)
    return entries


def compute_transition_coverage(
    entries: Sequence[PsbTraceEntry],
    state_machines: Sequence[StateMachine],
) -> TransitionCoverageReport:
    """Compute state-transition and event coverage from parsed PowerSimBuilder trace entries."""
    expected_edges: Set[Tuple[str, str, str]] = set()
    expected_events: Set[Tuple[str, str]] = set()

    for sm in state_machines:
        layer = (getattr(sm, "layer_name", "") or getattr(sm, "name", "") or "").strip()
        for ev_name in sm.events.keys():
            if ev_name:
                expected_events.add((layer, ev_name))
        for tr in sm.transitions:
            src = (getattr(tr, "from_state", "") or getattr(tr, "source", "") or "").strip()
            dst = (getattr(tr, "to_state", "") or getattr(tr, "target", "") or "").strip()
            if src and dst:
                expected_edges.add((layer, src, dst))

    observed_edges: Set[Tuple[str, str, str]] = set()
    observed_events: Set[Tuple[str, str]] = set()
    unexpected: List[str] = []

    for e in entries:
        if e.kind == "STATE" and e.layer and e.from_state and e.to_state:
            edge = (e.layer, e.from_state, e.to_state)
            observed_edges.add(edge)
            if expected_edges and edge not in expected_edges:
                lbl = f"{e.layer}: {e.from_state} -> {e.to_state}"
                if lbl not in unexpected:
                    unexpected.append(lbl)
        elif e.kind == "IRQ" and e.layer and e.event_name:
            observed_events.add((e.layer, e.event_name))

    covered_edges = expected_edges & observed_edges
    uncovered_edges = expected_edges - observed_edges
    fired = expected_events & observed_events
    unfired = expected_events - observed_events

    return TransitionCoverageReport(
        total_transitions=len(expected_edges),
        covered_transitions=len(covered_edges),
        covered_list=sorted(f"{l}: {s} -> {d}" for l, s, d in covered_edges),
        uncovered_list=sorted(f"{l}: {s} -> {d}" for l, s, d in uncovered_edges),
        fired_events=sorted(f"{l}:{ev}" for l, ev in fired),
        unfired_events=sorted(f"{l}:{ev}" for l, ev in unfired),
        unexpected_transitions=unexpected,
    )
