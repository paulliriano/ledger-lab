"""Research notes with a fixed evidence structure. A note missing a required field will not render."""

from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date


@dataclass(frozen=True)
class ResearchNote:
    symbol: str
    as_of: date
    observed_event: str
    sources: tuple[str, ...]  # each "description - url - retrieved timestamp"
    known: tuple[str, ...]
    uncertain: tuple[str, ...]
    bull_case: tuple[str, ...]
    bear_case: tuple[str, ...]
    catalysts: tuple[str, ...]
    counterarguments: tuple[str, ...]
    key_risks: tuple[str, ...]
    portfolio_exposure: str  # "UNVERIFIED" unless an authorized import exists
    invalidation: tuple[str, ...]
    historically_tested: str  # e.g. "No. Untested signal." or a backtest id
    available_at_decision_time: str
    stance: str  # "research only" | "watch" | "paper-test candidate" | "avoid"
    model_generated: bool = True  # True = an AI wrote the interpretation; numbers come from code

    def validate(self) -> list[str]:
        problems = []
        for f in fields(self):
            v = getattr(self, f.name)
            if v in ("", (), None):
                problems.append(f"missing {f.name}")
        if self.stance not in ("research only", "watch", "paper-test candidate", "avoid"):
            problems.append("stance must be research only / watch / paper-test candidate / avoid")
        return problems

    def to_markdown(self) -> str:
        problems = self.validate()
        if problems:
            raise ValueError("research note incomplete: " + "; ".join(problems))

        def bl(items: tuple[str, ...]) -> str:
            return "\n".join(f"- {x}" for x in items)

        tag = "AI-written interpretation; figures from data pulls" if self.model_generated else "human-written"
        return f"""---
type: research
symbol: {self.symbol}
date: {self.as_of.isoformat()}
stance: {self.stance}
tags: [research, {self.symbol.lower()}]
---
# {self.symbol} research note, {self.as_of:%b %d %Y}

> {tag}. Not financial advice. Stance is **{self.stance}**, never an instruction to trade.

## Observed event
{self.observed_event}

## Sources
{bl(self.sources)}

## Known
{bl(self.known)}

## Uncertain
{bl(self.uncertain)}

## Bull case
{bl(self.bull_case)}

## Bear case
{bl(self.bear_case)}

## Catalysts
{bl(self.catalysts)}

## Counterarguments
{bl(self.counterarguments)}

## Key risks
{bl(self.key_risks)}

## Portfolio exposure
{self.portfolio_exposure}

## What would invalidate this
{bl(self.invalidation)}

## Tested historically?
{self.historically_tested}

## Was it knowable at decision time?
{self.available_at_decision_time}
"""
