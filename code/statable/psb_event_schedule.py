"""PowerSimBuilder v1.20.0 Event Schedule JSON export, import, and validation.

Generates and validates JSON schedules compatible with PowerSimBuilder's
``EventScheduleEntry`` / ``LiveEventDispatcher`` (``PSB_EVENT_SCHEDULE_FILE``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from statable.global_defs import GlobalDefinitions
from statable.model import EventDeliveryType
from statable.state_machine import StateMachine


@dataclass
class PsbScheduleItem:
    """Single PowerSimBuilder EventScheduleEntry-compatible item."""

    time: float = 0.0
    kind: str = "event"  # "event" | "global" | "input"
    target: str = ""
    layer: str = ""
    event: str = ""
    port: str = ""
    value: float = 1.0
    enabled: bool = True
    live_button: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "time": float(self.time),
            "kind": str(self.kind or "event"),
            "target": str(self.target or ""),
            "layer": str(self.layer or ""),
            "event": str(self.event or ""),
            "port": str(self.port or ""),
            "value": float(self.value),
            "enabled": bool(self.enabled),
            "live_button": bool(self.live_button),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PsbScheduleItem":
        return cls(
            time=float(data.get("time", 0.0) or 0.0),
            kind=str(data.get("kind", "event") or "event").strip().lower(),
            target=str(data.get("target", "") or "").strip(),
            layer=str(data.get("layer", "") or "").strip(),
            event=str(data.get("event", "") or "").strip(),
            port=str(data.get("port", "") or "").strip(),
            value=float(data.get("value", 1.0) if data.get("value") is not None else 1.0),
            enabled=bool(data.get("enabled", True)),
            live_button=bool(data.get("live_button", True)),
        )


@dataclass
class PsbScheduleImportResult:
    """Result of importing & validating a PowerSimBuilder Event Schedule JSON."""

    items: List[PsbScheduleItem] = field(default_factory=list)
    matched_count: int = 0
    warnings: List[str] = field(default_factory=list)


def _try_parse_float(raw: Any, default: float = 0.0) -> float:
    if raw is None:
        return default
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip()
    if not s:
        return default
    try:
        return float(s)
    except ValueError:
        try:
            return float(int(s, 0))
        except ValueError:
            return default


def build_default_schedule_from_project(
    state_machines: Sequence[StateMachine],
    global_defs: Optional[GlobalDefinitions] = None,
    t_end: float = 300.0,
    include_globals: bool = True,
) -> List[PsbScheduleItem]:
    """Create a starter PowerSimBuilder Event Schedule from StaTable layers & variables."""
    items: List[PsbScheduleItem] = []
    candidates: List[Tuple[str, str]] = []
    for sm in state_machines:
        layer_name = (getattr(sm, "layer_name", "") or getattr(sm, "name", "") or "").strip()
        for ev_name, ev in sm.events.items():
            if not ev_name:
                continue
            candidates.append((layer_name, ev.name))

    n_ev = len(candidates)
    for idx, (layer_name, ev_name) in enumerate(candidates):
        t_val = round((t_end * (idx + 1)) / (n_ev + 1), 2) if n_ev > 0 else 0.0
        items.append(
            PsbScheduleItem(
                time=t_val,
                kind="event",
                target="",
                layer=layer_name,
                event=ev_name,
                port="",
                value=1.0,
                enabled=True,
                live_button=True,
            )
        )

    if include_globals and global_defs is not None:
        vars_seq = getattr(global_defs, "variables", None)
        if vars_seq is None:
            vars_seq = getattr(global_defs, "system_variables", []) or []
        for var in vars_seq:
            vname = (getattr(var, "name", "") or "").strip()
            if not vname:
                continue
            raw_init = getattr(var, "default_value", None)
            if raw_init is None or raw_init == "":
                raw_init = getattr(var, "initial_value", 0.0)
            init_val = _try_parse_float(raw_init, 0.0)
            items.append(
                PsbScheduleItem(
                    time=0.0,
                    kind="global",
                    target="",
                    layer="",
                    event="",
                    port=vname,
                    value=init_val,
                    enabled=False,
                    live_button=True,
                )
            )
    return items


def serialize_psb_event_schedule(items: Iterable[PsbScheduleItem]) -> str:
    """Serialize schedule items to BOM-free UTF-8 JSON for PowerSimBuilder."""
    payload = [item.to_dict() for item in items]
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def export_psb_event_schedule(path: str | Path, items: Iterable[PsbScheduleItem]) -> Path:
    """Write PowerSimBuilder Event Schedule JSON to ``path`` (UTF-8 without BOM)."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(serialize_psb_event_schedule(items), encoding="utf-8")
    return out_path


def validate_schedule_against_project(
    items: Sequence[PsbScheduleItem],
    state_machines: Sequence[StateMachine],
    global_defs: Optional[GlobalDefinitions] = None,
) -> PsbScheduleImportResult:
    """Validate imported schedule entries against StaTable layers, events, and globals."""
    layer_events: Dict[str, set[str]] = {}
    all_events: set[str] = set()
    for sm in state_machines:
        ev_set = {name for name in sm.events.keys() if name}
        layer_name = (getattr(sm, "layer_name", "") or getattr(sm, "name", "") or "").strip()
        layer_events[layer_name] = ev_set
        all_events.update(ev_set)

    sys_vars: set[str] = set()
    if global_defs is not None:
        vars_seq = getattr(global_defs, "variables", None)
        if vars_seq is None:
            vars_seq = getattr(global_defs, "system_variables", []) or []
        for var in vars_seq:
            vname = (getattr(var, "name", "") or "").strip()
            if vname:
                sys_vars.add(vname)

    matched = 0
    warnings: List[str] = []
    for idx, item in enumerate(items, start=1):
        if item.kind == "event":
            if item.layer:
                if item.layer not in layer_events:
                    warnings.append(f"Row {idx}: Layer '{item.layer}' not found in open tabs.")
                elif item.event not in layer_events[item.layer]:
                    warnings.append(
                        f"Row {idx}: Event '{item.event}' not found in layer '{item.layer}'."
                    )
                else:
                    matched += 1
            elif item.event not in all_events:
                warnings.append(f"Row {idx}: Event '{item.event}' not found in any layer.")
            else:
                matched += 1
        elif item.kind == "global":
            var_name = item.port or item.event
            if var_name not in sys_vars:
                warnings.append(
                    f"Row {idx}: SystemVariable '{var_name}' not defined in GlobalDefinitions."
                )
            else:
                matched += 1
        else:
            # HW input/source port (e.g. Door Open Switch.value) lives in PowerSimBuilder
            matched += 1

    return PsbScheduleImportResult(
        items=list(items),
        matched_count=matched,
        warnings=warnings,
    )


def import_psb_event_schedule(
    path: str | Path,
    state_machines: Sequence[StateMachine],
    global_defs: Optional[GlobalDefinitions] = None,
) -> PsbScheduleImportResult:
    """Load and validate a PowerSimBuilder Event Schedule JSON file."""
    raw = Path(path).read_text(encoding="utf-8-sig")
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("PowerSimBuilder Event Schedule JSON must be a JSON array.")
    items = [PsbScheduleItem.from_dict(entry) for entry in data if isinstance(entry, dict)]
    return validate_schedule_against_project(items, state_machines, global_defs)


def format_psb_irq_label(delivery_type: EventDeliveryType, event_name: str, isr_used: bool = False) -> str:
    """Return a concise PowerSimBuilder IRQ / Queue mapping label for StaTable UI."""
    if not event_name:
        return "(completion)"
    if delivery_type == EventDeliveryType.DIRECT:
        return f"ISR -> irq_{event_name}"
    if delivery_type == EventDeliveryType.DOUBLE:
        return f"ISR (DOUBLE) -> irq_{event_name}"
    if isr_used:
        return f"SW Queue (ISR used)"
    return "SW Queue"
