"use client";

import { useMemo, useState } from "react";

const agents = [
  {
    id: "01",
    name: "Research Lead",
    lane: "Intake & Decomposition",
    route: "QwenPaw → OpenClaw",
    skill: "research-intake-plan",
    output: "Reviewable task graph",
  },
  {
    id: "02",
    name: "Protocol Planner",
    lane: "Protocol Design",
    route: "QwenPaw → OpenClaw",
    skill: "freeze-experiment-protocol",
    output: "Versioned protocol hash",
  },
  {
    id: "03",
    name: "Training Operator",
    lane: "Execution Control",
    route: "Hermes → OpenClaw",
    skill: "submit-governed-experiment",
    output: "Approved run receipt",
  },
  {
    id: "04",
    name: "Failure Recovery",
    lane: "Reconciliation",
    route: "Hermes → QwenPaw",
    skill: "recover-from-checkpoint",
    output: "Recovery candidate / unknown",
  },
  {
    id: "05",
    name: "Evidence Auditor",
    lane: "Evidence & Retention",
    route: "QwenPaw → OpenClaw",
    skill: "verify-research-evidence",
    output: "Claim gate + TraceBundle",
  },
];

const trace = [
  { label: "Question scoped", actor: "Research Lead", state: "candidate", note: "Only approved context references enter the lane." },
  { label: "Protocol frozen", actor: "Protocol Planner", state: "hash bound", note: "Version, dataset, environment and acceptance criteria are immutable." },
  { label: "Action prepared", actor: "Training Operator", state: "waiting approval", note: "Side effects cannot begin before the exact action hash is approved." },
  { label: "Human approval", actor: "MIS authority", state: "approved", note: "Approval is scoped, expiring and single-use." },
  { label: "Run reconciled", actor: "Failure Recovery", state: "evidence closed", note: "Ambiguous outcomes remain unknown; silent retries are rejected." },
  { label: "Claim evaluated", actor: "Independent reviewer", state: "passed", note: "A non-controller reviewer opens the final claim gate." },
  { label: "Trace sealed", actor: "Evidence Auditor", state: "read-only replay", note: "Stable IDs, hashes and summaries persist—not prompts or transcripts." },
];

const skills = [
  "research-intake-plan",
  "freeze-experiment-protocol",
  "submit-governed-experiment",
  "monitor-and-reconcile-experiment",
  "recover-from-checkpoint",
  "verify-research-evidence",
  "curate-research-memory",
];

const metrics = [
  ["1450", "core static checks"],
  ["86", "runtime checks"],
  ["19 / 19", "semantic attacks rejected"],
  ["10 / 10", "stable trace rebuilds"],
  ["7", "Skill E2E paths"],
  ["0", "replay side effects"],
];

export default function Home() {
  const [selectedAgent, setSelectedAgent] = useState(0);
  const [traceStep, setTraceStep] = useState(0);
  const [mode, setMode] = useState<"normal" | "failure">("normal");

  const activeTrace = useMemo(() => {
    if (mode === "normal") return trace;
    return trace.map((step, index) =>
      index === 4
        ? { ...step, label: "Runtime unavailable", state: "blocked", note: "No compatible runtime exists. The controller emits structured blocked evidence and stops." }
        : step,
    );
  }, [mode]);

  const current = activeTrace[traceStep];

  function runTrace() {
    setTraceStep((value) => (value + 1) % activeTrace.length);
  }

  return (
    <main>
      <nav className="topbar" aria-label="Primary navigation">
        <a className="brand" href="#top" aria-label="ResearchOps home">
          <span className="brand-mark">R</span>
          <span>ResearchOps Fabric</span>
        </a>
        <div className="nav-links">
          <a href="#architecture">Architecture</a>
          <a href="#agents">Agents</a>
          <a href="#trace">Trace replay</a>
        </div>
        <span className="status-pill"><i /> Local Phase B verified</span>
      </nav>

      <section className="hero" id="top">
        <div className="hero-copy">
          <div className="eyebrow">GOAI · AGENT INFRA · M1</div>
          <h1>Research execution<br /><em>you can prove.</em></h1>
          <p className="hero-lead">
            Five bounded agents turn a research question into an approved,
            evidence-closed and replayable workflow—without storing raw prompts,
            transcripts, secrets or hidden reasoning.
          </p>
          <div className="hero-actions">
            <a className="button primary" href="#trace">Run the evidence loop <span>↘</span></a>
            <a className="button secondary" href="#architecture">Explore the control planes</a>
          </div>
          <div className="proof-row" aria-label="Proof summary">
            <div><b>5</b><span>conversation lanes</span></div>
            <div><b>7</b><span>versioned Skills</span></div>
            <div><b>0</b><span>replay writes</span></div>
          </div>
        </div>
        <div className="control-orbit" aria-label="Control Fabric architecture illustration">
          <div className="orbit orbit-one" />
          <div className="orbit orbit-two" />
          <div className="control-core">
            <span>CONTROL</span>
            <strong>FABRIC</strong>
            <small>identity ∩ skill ∩ lane ∩ authority</small>
          </div>
          <span className="orbit-label label-one">MIS</span>
          <span className="orbit-label label-two">AgentTeams</span>
          <span className="orbit-label label-three">Research Lab</span>
          <span className="orbit-label label-four">Runtime</span>
        </div>
      </section>

      <section className="section architecture" id="architecture">
        <div className="section-heading">
          <div><span className="section-number">01</span><p>Authority by design</p></div>
          <h2>Collaboration is not authority.</h2>
          <p>Each plane proves only what it owns. No second ledger, no silent privilege expansion.</p>
        </div>
        <div className="planes-grid">
          <article className="plane indigo">
            <span>01 · Collaboration</span>
            <h3>AgentTeams</h3>
            <p>Role orchestration, bounded context references and five conversation lanes.</p>
            <small>v1.2.2 design baseline</small>
          </article>
          <article className="plane blue">
            <span>02 · Runtime selection</span>
            <h3>Multi-model routing</h3>
            <p>Primary and fallback routes keep the same or narrower input and tool scope.</p>
            <small>QwenPaw · OpenClaw · Hermes</small>
          </article>
          <article className="plane orange">
            <span>03 · Governance</span>
            <h3>AgentOps MIS</h3>
            <p>Task, approval, PreparedAction, exact-hash execution and immutable audit.</p>
            <small>governance authority</small>
          </article>
          <article className="plane green">
            <span>04 · Research semantics</span>
            <h3>Research Lab</h3>
            <p>Protocol, trial, provenance and scientific claim-gate semantics.</p>
            <small>scientific authority</small>
          </article>
        </div>
      </section>

      <section className="section agents-section" id="agents">
        <div className="section-heading compact">
          <div><span className="section-number">02</span><p>Five lanes, one control point</p></div>
          <h2>Every handoff is bounded.</h2>
        </div>
        <div className="agents-layout">
          <div className="agent-list" role="tablist" aria-label="Agent conversation lanes">
            {agents.map((agent, index) => (
              <button
                key={agent.id}
                className={selectedAgent === index ? "agent-row active" : "agent-row"}
                onClick={() => setSelectedAgent(index)}
                role="tab"
                aria-selected={selectedAgent === index}
              >
                <span>{agent.id}</span>
                <b>{agent.name}</b>
                <small>{agent.lane}</small>
                <i>→</i>
              </button>
            ))}
          </div>
          <article className="agent-detail">
            <div className="detail-topline">
              <span>Conversation lane {agents[selectedAgent].id}</span>
              <span className="scope-badge">bounded scope</span>
            </div>
            <h3>{agents[selectedAgent].name}</h3>
            <div className="route-line">
              <span>MODEL ROUTE</span>
              <b>{agents[selectedAgent].route}</b>
            </div>
            <div className="detail-grid">
              <div><span>Assigned Skill</span><strong>{agents[selectedAgent].skill}</strong></div>
              <div><span>Candidate output</span><strong>{agents[selectedAgent].output}</strong></div>
            </div>
            <div className="boundary-note">
              <span className="lock">×</span>
              <p><b>Never transferred:</b> raw prompts, response bodies, hidden reasoning, credentials, broad workspace access or canonical memory.</p>
            </div>
          </article>
        </div>
      </section>

      <section className="skills-strip" aria-label="Seven ResearchOps Skills">
        <div className="skills-label"><span>03</span><b>Seven versioned Skills</b></div>
        <div className="skills-track">
          {skills.map((skill, index) => <span key={skill}><i>{String(index + 1).padStart(2, "0")}</i>{skill}</span>)}
        </div>
      </section>

      <section className="section trace-section" id="trace">
        <div className="section-heading trace-heading">
          <div><span className="section-number">04</span><p>Interactive reference demo</p></div>
          <h2>Replay the evidence, not the conversation.</h2>
          <div className="mode-switch" aria-label="Scenario mode">
            <button className={mode === "normal" ? "active" : ""} onClick={() => { setMode("normal"); setTraceStep(0); }}>Normal flow</button>
            <button className={mode === "failure" ? "active" : ""} onClick={() => { setMode("failure"); setTraceStep(0); }}>Runtime outage</button>
          </div>
        </div>
        <div className="trace-console">
          <div className="trace-progress">
            {activeTrace.map((step, index) => (
              <button
                key={`${mode}-${step.label}`}
                className={index === traceStep ? "trace-dot current" : index < traceStep ? "trace-dot complete" : "trace-dot"}
                onClick={() => setTraceStep(index)}
                aria-label={`Show step ${index + 1}: ${step.label}`}
              ><span>{index + 1}</span><small>{step.label}</small></button>
            ))}
          </div>
          <div className="trace-output">
            <div className="terminal-bar"><span /><span /><span /><b>trace://goai-m1/reference-run</b></div>
            <div className="terminal-body">
              <span className="event-id">EVENT {String(traceStep).padStart(3, "0")}</span>
              <h3>{current.label}</h3>
              <dl>
                <div><dt>actor</dt><dd>{current.actor}</dd></div>
                <div><dt>state</dt><dd className={current.state === "blocked" ? "blocked" : "ok"}>{current.state}</dd></div>
                <div><dt>sequence</dt><dd>{traceStep} / {activeTrace.length - 1}</dd></div>
                <div><dt>redaction</dt><dd className="ok">applied · safe</dd></div>
              </dl>
              <p>{current.note}</p>
              <div className="hash-line"><span>bundle_hash</span><code>sha256:91c2ea76…d21acf7</code></div>
              <div className="trace-controls">
                <button onClick={() => setTraceStep(Math.max(0, traceStep - 1))} disabled={traceStep === 0}>← Previous</button>
                <button className="run-button" onClick={runTrace}>{traceStep === activeTrace.length - 1 ? "Restart trace" : "Advance trace"} →</button>
              </div>
            </div>
          </div>
        </div>
        <p className="demo-boundary"><b>Evidence boundary:</b> this page demonstrates the verified local reference-runtime contract. It does not claim live AgentTeams/provider calls, GPU execution, production MIS writes or scientific validity.</p>
      </section>

      <section className="metrics-section">
        <div className="metrics-intro">
          <span>05 · Verified locally</span>
          <h2>Failure-first by default.</h2>
          <p>Every number below is backed by deterministic repository checks at commit <code>72be9e95</code>.</p>
        </div>
        <div className="metrics-grid">
          {metrics.map(([value, label]) => <div key={label}><b>{value}</b><span>{label}</span></div>)}
        </div>
      </section>

      <footer>
        <div className="brand"><span className="brand-mark">R</span><span>ResearchOps Fabric</span></div>
        <p>GOAI Agent Infra · M1 · ResearchOps Skill & Trace Fabric</p>
        <span>Local Phase B reference runtime</span>
      </footer>
    </main>
  );
}
