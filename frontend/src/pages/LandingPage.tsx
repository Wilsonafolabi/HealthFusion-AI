import { useState } from "react";
import { ArrowDownRight, ArrowRight } from "lucide-react";
import data from "../data/landing.json";
import { NumberTicker } from "../components/NumberTicker";

const chapters = [
  { id: "overview", number: "01", name: "Read the evidence", detail: "Where pressure sits today" },
  { id: "predictive", number: "02", name: "Examine the forecast", detail: "Which systems may strain next" },
  { id: "workbench", number: "03", name: "Test a response", detail: "What an allocation could change" },
];

const modules = [
  { name: "Evidence", pages: [["Capacity & recovery", "capacity"], ["Workforce", "workforce"], ["Spending & efficiency", "spending"], ["Disease trends", "disease"]] },
  { name: "Decision support", pages: [["Resilience index", "resilience"], ["AI assistant", "assistant"], ["Resource scenarios", "sustainability_scenarios"]] },
  { name: "Operations", pages: [["Supply availability", "supply"], ["Procurement & waste", "procurement_waste"], ["Environmental impact", "environmental"]] },
];

const tierClass = (tier: string) => tier === "Critical Vulnerability" ? "critical" : tier === "Strained" ? "strained" : "moderate";

export function LandingPage({ onNavigate }: { onNavigate: (page: string) => void }) {
  const [selected, setSelected] = useState<(typeof data.systems)[number] | null>(null);
  const tierCounts = data.systems.reduce<Record<string, number>>((counts, system) => ({ ...counts, [system.tier]: (counts[system.tier] || 0) + 1 }), {});

  return <div className="landing">
    <header className="landing-header"><div className="landing-container landing-header-inner">
      <button className="brand-lockup" onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })} aria-label="HealthResilience home"><img src="/healthresilience-mark.svg" alt="" width="35" height="35" className="brand-mark" /><span><strong>HealthResilience</strong><small>TEAM FUSION / 10ALYTICS</small></span></button>
      <button className="landing-header-link" onClick={() => onNavigate("overview")}>Open the workspace <ArrowRight size={17} /></button>
    </div></header>

    <main>
      <section className="atlas-hero"><div className="landing-container atlas-hero-grid">
        <div className="atlas-copy"><div className="eyebrow">Health systems / synthetic case study</div><h1>Pressure is visible.<br /><em>Choices can be tested.</em></h1><p>One connected view of capacity, workforce and resilience across {data.coverage.countries} countries. Follow the signal, inspect the risk, then explore a response.</p><div className="atlas-actions"><button className="button-primary button-large" onClick={() => onNavigate("overview")}>Explore the case study <ArrowRight size={18} /></button><button className="button-text" onClick={() => document.getElementById("demo")?.scrollIntoView({ behavior: "smooth" })}>See the demo path <ArrowDownRight size={18} /></button></div><div className="atlas-copy-foot"><span>01 / 03</span><span>Evidence → Forecast → Decision</span></div></div>
        <div className="atlas-panel"><div className="atlas-panel-head"><span>SYSTEM RESILIENCE ATLAS</span><span>2024 Q4 / {data.coverage.systems} SYSTEMS</span></div><div className="atlas-field" aria-label={`Resilience scores for ${data.coverage.systems} synthetic regional health systems`}>
          {data.systems.map((system, index) => <button key={system.code} className={`atlas-cell ${tierClass(system.tier)}`} style={{ animationDelay: `${Math.min(index * 4, 680)}ms` }} title={`${system.country} · ${system.code} · ${system.tier} · score ${system.score}`} aria-label={`${system.country}, ${system.code}: ${system.tier}, score ${system.score}`} onMouseEnter={() => setSelected(system)} onFocus={() => setSelected(system)} onMouseLeave={() => setSelected(null)} onBlur={() => setSelected(null)} />)}
        </div><div className="atlas-panel-foot"><div className="atlas-readout"><span>{selected ? selected.code : "212 regional systems"}</span><strong>{selected ? `${selected.score} / 100` : "A landscape of uneven resilience"}</strong><small>{selected ? `${selected.country} · ${selected.tier}` : "Hover over a cell to inspect one system"}</small></div><div className="atlas-key"><span><i className="moderate" />{tierCounts["Moderate Resilience"] || 0} moderate</span><span><i className="strained" />{tierCounts.Strained || 0} strained</span><span><i className="critical" />{tierCounts["Critical Vulnerability"] || 0} critical</span></div></div></div>
      </div></section>

      <section className="landing-metrics"><div className="landing-container metrics-grid"><div><span>THE CASE STUDY</span><strong><NumberTicker value={data.coverage.countries} /></strong><small>countries</small></div><div><span>CAPACITY / 2024 Q4</span><strong><NumberTicker value={data.metrics.icu} decimals={1} />%</strong><small>mean ICU occupancy</small></div><div><span>RECOVERY / 2024 Q4</span><strong><NumberTicker value={data.metrics.wait} decimals={1} /></strong><small>mean elective wait, weeks</small></div><div><span>FORECAST / 2025 Q1</span><strong><NumberTicker value={data.metrics.elevated} /></strong><small>systems above the elevated risk threshold</small></div></div></section>

      <section id="demo" className="landing-container story-section"><div className="story-intro"><span className="eyebrow">A guided demo</span><h2>From a signal<br />to a decision.</h2><p>Move through the project in three steps. Each chapter answers a different question about the same synthetic health systems.</p></div><div className="story-chapters">{chapters.map((chapter) => <button key={chapter.id} onClick={() => onNavigate(chapter.id)}><span>{chapter.number}</span><div><small>{chapter.detail}</small><strong>{chapter.name}</strong></div><ArrowRight size={21} /></button>)}</div></section>

      <section className="landing-directory"><div className="landing-container"><div className="directory-heading"><span className="eyebrow">Inside the workspace</span><h2>Explore the full study.</h2><p>Evidence, decision tools and operational inputs in one place.</p></div><div className="directory-grid">{modules.map((module) => <div key={module.name} className="directory-column"><h3>{module.name}</h3>{module.pages.map(([name, id]) => <button key={id} onClick={() => onNavigate(id)}>{name}<ArrowRight size={16} /></button>)}</div>)}</div></div></section>
    </main><footer className="landing-footer"><div className="landing-container"><strong>HealthResilience · Team Fusion</strong><span>All case-study values are synthetic. Forecasts and scenarios support exploration; they are not observed outcomes or clinical advice.</span></div></footer>
  </div>;
}
