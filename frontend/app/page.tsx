"use client";

import { Download, RefreshCw, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

type QueryRow = {
  id: number;
  text: string;
  source: string;
  url: string;
  raw_score: number;
  category: string;
  competition_score: number;
  competition: "low" | "medium" | "high";
  opportunity_score: number;
  naive_has_content: boolean;
  created_at: string;
};

type Stats = {
  total: number;
  gaps: number;
  high_opportunity_count: number;
  total_volume: number;
  sources: number;
};

type IntentMode = "tight" | "balanced" | "wide";

type ScrapeConfig = {
  intent_mode: IntentMode;
  user_overrides: boolean;
  sources: string[];
  source_floors: Record<string, number>;
  post_types: string[];
  recency_days: number;
  categories: string[];
  max_results: number;
  clear_existing: boolean;
};

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";
const CATEGORIES = ["formation", "banking", "identity", "kyc", "infrastructure", "deployment", "mcp-discovery"];
const FILTER_CATEGORIES = ["all", "formation", "banking", "identity", "kyc", "infrastructure", "deployment"];
const SOURCE_LIST = ["r/AIAgents", "r/LangChain", "r/entrepreneur", "r/startups", "Hacker News", "Stack Overflow"];
const SOURCE_COLORS: Record<string, string> = {
  "r/AIAgents": "#ff6b6b",
  "r/LangChain": "#4ecdc4",
  "r/entrepreneur": "#ffe66d",
  "r/startups": "#a8e6cf",
  "Hacker News": "#ff9f43",
  "Stack Overflow": "#4a9eff",
};
const CAT_COLORS: Record<string, { bg: string; text: string }> = {
  formation: { bg: "#0f2a1a", text: "#3ecf78" },
  banking: { bg: "#081828", text: "#4a9eff" },
  identity: { bg: "#1a1228", text: "#a78bfa" },
  kyc: { bg: "#2a1e08", text: "#e8a23a" },
  infrastructure: { bg: "#0a1a2a", text: "#38bdf8" },
  deployment: { bg: "#2a1008", text: "#f97316" },
  "mcp-discovery": { bg: "#1a1228", text: "#a78bfa" },
};

const PRESETS: Record<IntentMode, { label: string; range: string; best: string; config: Partial<ScrapeConfig> }> = {
  tight: {
    label: "Tight",
    range: "8-15",
    best: "only the gold",
    config: {
      recency_days: 90,
      max_results: 15,
      post_types: ["questions", "help", "ask_hn"],
      source_floors: { "r/AIAgents": 5, "r/LangChain": 5, "r/entrepreneur": 10, "r/startups": 10, "Hacker News": 10, "Stack Overflow": 2 },
    },
  },
  balanced: {
    label: "Balanced",
    range: "30-60",
    best: "weekly run",
    config: {
      recency_days: 180,
      max_results: 60,
      post_types: ["questions", "help", "discussion", "ask_hn"],
      source_floors: { "r/AIAgents": 3, "r/LangChain": 3, "r/entrepreneur": 8, "r/startups": 8, "Hacker News": 5, "Stack Overflow": 1 },
    },
  },
  wide: {
    label: "Wide",
    range: "80-120",
    best: "exploration",
    config: {
      recency_days: 365,
      max_results: 120,
      post_types: ["questions", "help", "discussion"],
      source_floors: { "r/AIAgents": 1, "r/LangChain": 1, "r/entrepreneur": 3, "r/startups": 3, "Hacker News": 1, "Stack Overflow": 0 },
    },
  },
};

const defaultConfig: ScrapeConfig = {
  intent_mode: "balanced",
  user_overrides: false,
  sources: SOURCE_LIST,
  source_floors: PRESETS.balanced.config.source_floors as Record<string, number>,
  post_types: PRESETS.balanced.config.post_types as string[],
  recency_days: 180,
  categories: CATEGORIES,
  max_results: 60,
  clear_existing: true,
};

export default function Home() {
  const [rows, setRows] = useState<QueryRow[]>([]);
  const [stats, setStats] = useState<Stats>({ total: 0, gaps: 0, high_opportunity_count: 0, total_volume: 0, sources: 0 });
  const [category, setCategory] = useState("all");
  const [sources, setSources] = useState<Set<string>>(new Set());
  const [competition, setCompetition] = useState<string | null>(null);
  const [sort, setSort] = useState("opportunity");
  const [search, setSearch] = useState("");
  const [scraping, setScraping] = useState(false);
  const [jobText, setJobText] = useState("");
  const [config, setConfig] = useState<ScrapeConfig>(defaultConfig);

  const load = async () => {
    const params = new URLSearchParams();
    if (category !== "all") params.set("category", category);
    if (competition) params.set("competition", competition);
    params.set("sort", sort);
    const [queryRes, statsRes] = await Promise.all([fetch(`${API_BASE}/queries?${params}`), fetch(`${API_BASE}/stats`)]);
    setRows(await queryRes.json());
    setStats(await statsRes.json());
  };

  useEffect(() => {
    load().catch(() => setJobText("API offline"));
  }, [category, competition, sort]);

  const visible = useMemo(() => rows.filter((row) => {
    if (sources.size > 0 && !sources.has(row.source)) return false;
    if (search && !row.text.toLowerCase().includes(search.toLowerCase())) return false;
    return true;
  }), [rows, sources, search]);

  const categoryCounts = useMemo(() => {
    const counts: Record<string, number> = { all: rows.length };
    rows.forEach((row) => (counts[row.category] = (counts[row.category] ?? 0) + 1));
    return counts;
  }, [rows]);

  const maxVolume = Math.max(1, ...rows.map((row) => row.raw_score));
  const expectedText = `~${PRESETS[config.intent_mode].range} posts expected`;

  const applyPreset = (mode: IntentMode) => {
    setConfig((current) => ({
      ...current,
      ...PRESETS[mode].config,
      intent_mode: mode,
      user_overrides: false,
    } as ScrapeConfig));
  };

  const updateConfig = (patch: Partial<ScrapeConfig>) => setConfig((current) => ({ ...current, ...patch, user_overrides: true }));

  const toggleArray = (key: "sources" | "post_types" | "categories", value: string) => {
    updateConfig({
      [key]: config[key].includes(value) ? config[key].filter((item) => item !== value) : [...config[key], value],
    } as Partial<ScrapeConfig>);
  };

  const triggerScrape = async () => {
    setScraping(true);
    setJobText("queued");
    try {
      const created = await fetch(`${API_BASE}/scrape`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(config),
      }).then((res) => res.json());
      let latest = created;
      while (latest.status === "queued" || latest.status === "running") {
        await new Promise((resolve) => setTimeout(resolve, 1400));
        latest = await fetch(`${API_BASE}/scrape/${created.job_id}`).then((res) => res.json());
        setJobText(latest.status);
      }
      setJobText(`${latest.status} · ${latest.inserted ?? 0} new`);
      await load();
    } catch {
      setJobText("scrape failed");
    } finally {
      setScraping(false);
    }
  };

  const exportCSV = () => {
    const header = ["Query", "Source", "Category", "Volume", "Competition", "Naive Content", "Opportunity Score", "URL"];
    const csv = [header, ...visible.map((row) => [row.text, row.source, row.category, String(row.raw_score), row.competition, row.naive_has_content ? "Yes" : "No", String(row.opportunity_score), row.url])]
      .map((line) => line.map((cell) => `"${cell.replaceAll('"', '""')}"`).join(","))
      .join("\n");
    const link = document.createElement("a");
    link.href = `data:text/csv;charset=utf-8,${encodeURIComponent(csv)}`;
    link.download = "naive-query-gaps.csv";
    link.click();
  };

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="sidebarLogo"><div className="wordmark">naive</div><div className="sub">query discovery</div></div>
        <SidebarFilters category={category} setCategory={setCategory} categoryCounts={categoryCounts} sources={sources} setSources={setSources} rows={rows} competition={competition} setCompetition={setCompetition} />
        <div className="sidebarStats">
          <div className="miniStat"><div className="miniStatVal red">{stats.gaps}</div><div className="miniStatLabel">content gaps</div></div>
          <div className="miniStat"><div className="miniStatVal green">{stats.high_opportunity_count}</div><div className="miniStatLabel">high opportunity</div></div>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div><h1>Query Discovery Engine</h1><div className="subtitle">// {visible.length} queries · scraper tuned for {config.intent_mode}</div></div>
          <div className="topbarRight">
            <label className="searchWrap"><Search size={14} className="searchIcon" /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="filter queries..." /></label>
            <select value={sort} onChange={(event) => setSort(event.target.value)}>
              <option value="opportunity">Sort: Opportunity</option><option value="volume">Sort: Volume</option><option value="competition">Sort: Competition</option><option value="alpha">Sort: A-Z</option>
            </select>
            <button className="toolBtn" onClick={exportCSV}><Download size={14} /> export</button>
            <button className="toolBtn primary" onClick={triggerScrape} disabled={scraping || config.sources.length === 0 || config.categories.length === 0}>
              <RefreshCw size={14} className={scraping ? "spin" : ""} /> scrape
            </button>
          </div>
        </header>

        <section className="configPanel">
          <div className="configHead"><span>Scraper signal tuner</span><b>{expectedText}</b></div>
          <div className="intentGrid">
            {(Object.keys(PRESETS) as IntentMode[]).map((mode) => (
              <button key={mode} className={`intentCard ${config.intent_mode === mode ? "active" : ""}`} onClick={() => applyPreset(mode)}>
                <span>{PRESETS[mode].label}</span><b>{PRESETS[mode].range}</b><em>{PRESETS[mode].best}</em>
              </button>
            ))}
          </div>
          <div className="knobGrid">
            <div className="knobBlock">
              <div className="sidebarLabel">Sources and floors</div>
              {SOURCE_LIST.map((source) => {
                const max = source === "Stack Overflow" ? 20 : 50;
                return (
                  <label className="sourceKnob" key={source}>
                    <input type="checkbox" checked={config.sources.includes(source)} onChange={() => toggleArray("sources", source)} />
                    <span>{source}</span>
                    <input type="range" min={source === "Stack Overflow" ? 0 : 1} max={max} value={config.source_floors[source] ?? 1} onChange={(event) => updateConfig({ source_floors: { ...config.source_floors, [source]: Number(event.target.value) } })} />
                    <b>{config.source_floors[source] ?? 1}</b>
                  </label>
                );
              })}
            </div>
            <div className="knobBlock">
              <div className="sidebarLabel">Post type</div>
              {[
                ["questions", "Questions only"],
                ["help", "Help requests"],
                ["discussion", "Discussion"],
                ["ask_hn", "Ask HN only"],
              ].map(([value, label]) => (
                <button key={value} className={`pillBtn ${config.post_types.includes(value) ? "active" : ""}`} onClick={() => toggleArray("post_types", value)}>{label}</button>
              ))}
              <div className="sidebarLabel spaced">Recency</div>
              <div className="chipRow">{[30, 90, 180, 365].map((days) => <button key={days} className={`pillBtn ${config.recency_days === days ? "active" : ""}`} onClick={() => updateConfig({ recency_days: days })}>{days}d</button>)}</div>
              <label className="replaceRow"><input type="checkbox" checked={config.clear_existing} onChange={(event) => updateConfig({ clear_existing: event.target.checked })} /> replace current results</label>
            </div>
            <div className="knobBlock">
              <div className="sidebarLabel">Categories fetched</div>
              <div className="categoryPills">
                {CATEGORIES.map((cat) => <button key={cat} className={`pillBtn ${config.categories.includes(cat) ? "active" : ""}`} onClick={() => toggleArray("categories", cat)}>{cat.replace("-", "/")}</button>)}
              </div>
              <div className="sidebarLabel spaced">Max results</div>
              <input className="maxInput" type="number" min={5} max={200} value={config.max_results} onChange={(event) => updateConfig({ max_results: Number(event.target.value) })} />
            </div>
          </div>
        </section>

        <section className="statsRow">
          <Stat value={visible.length} label="total queries" tone="white" />
          <Stat value={visible.filter((row) => !row.naive_has_content).length} label="naive content gap" tone="red" />
          <Stat value={visible.filter((row) => row.opportunity_score >= 80 && !row.naive_has_content).length} label="high opportunity" tone="green" />
          <Stat value={visible.reduce((sum, row) => sum + row.raw_score, 0).toLocaleString()} label="total volume" tone="amber" />
          <Stat value={stats.sources} label="sources scraped" tone="blue" />
        </section>

        <div className="tableWrap">
          <table>
            <thead><tr><th># opp</th><th>Query</th><th>Source</th><th>Category</th><th>Volume</th><th>Competition</th><th>Naive content</th><th>Score</th></tr></thead>
            <tbody>{visible.map((row, index) => <QueryTableRow key={row.id} row={row} index={index} maxVolume={maxVolume} />)}</tbody>
          </table>
          {visible.length === 0 && <div className="emptyState">{jobText || "no queries match your filters"}</div>}
        </div>
        <footer className="tableFooter"><span>showing {visible.length} of {rows.length} queries</span><span>{jobText || "scrape settings control what gets fetched, not only what gets hidden"}</span></footer>
      </main>
    </div>
  );
}

function SidebarFilters({ category, setCategory, categoryCounts, sources, setSources, rows, competition, setCompetition }: {
  category: string; setCategory: (cat: string) => void; categoryCounts: Record<string, number>; sources: Set<string>; setSources: React.Dispatch<React.SetStateAction<Set<string>>>; rows: QueryRow[]; competition: string | null; setCompetition: (level: string | null) => void;
}) {
  const toggleSource = (source: string) => setSources((current) => {
    const next = new Set(current);
    next.has(source) ? next.delete(source) : next.add(source);
    return next;
  });
  return (
    <>
      <div className="sidebarSection"><div className="sidebarLabel">Category</div>{FILTER_CATEGORIES.map((cat) => <button key={cat} className={`catBtn ${category === cat ? "active" : ""}`} onClick={() => setCategory(cat)}>{cat === "all" ? "All queries" : cat}<span className="catCount">{categoryCounts[cat] ?? 0}</span></button>)}</div>
      <div className="sidebarSection"><div className="sidebarLabel">Source</div>{SOURCE_LIST.map((source) => <button key={source} className={`srcBtn ${sources.has(source) ? "active" : ""}`} onClick={() => toggleSource(source)}><span className="srcDot" style={{ background: SOURCE_COLORS[source] ?? "#888" }} />{source}</button>)}</div>
      <div className="sidebarSection"><div className="sidebarLabel">Competition</div>{["low", "medium", "high"].map((level) => <button key={level} className={`catBtn ${competition === level ? "active" : ""}`} onClick={() => setCompetition(competition === level ? null : level)}>{level}<span className="catCount">{rows.filter((row) => row.competition === level).length}</span></button>)}</div>
    </>
  );
}

function QueryTableRow({ row, index, maxVolume }: { row: QueryRow; index: number; maxVolume: number }) {
  const cat = CAT_COLORS[row.category] ?? { bg: "#1a1a1a", text: "#888" };
  const scoreClass = row.opportunity_score >= 80 ? "scoreHigh" : row.opportunity_score >= 60 ? "scoreMid" : "scoreLow";
  return (
    <tr>
      <td className="rank">{String(index + 1).padStart(2, "0")}</td>
      <td><a className="queryText" href={row.url} target="_blank">{row.text}</a></td>
      <td><span className="srcTag"><span style={{ background: SOURCE_COLORS[row.source] ?? "#888" }} />{row.source}</span></td>
      <td><span className="catTag" style={{ background: cat.bg, color: cat.text }}>{row.category}</span></td>
      <td><div className="vol"><span><i style={{ width: `${Math.round((row.raw_score / maxVolume) * 100)}%` }} /></span><b>{row.raw_score}</b></div></td>
      <td><span className={`compBadge ${row.competition}`}>{row.competition}</span></td>
      <td className={row.naive_has_content ? "naiveYes" : "naiveNone"}>{row.naive_has_content ? "exists" : "none"}</td>
      <td><div className={`scoreRing ${scoreClass}`}>{Math.round(row.opportunity_score)}</div></td>
    </tr>
  );
}

function Stat({ value, label, tone }: { value: number | string; label: string; tone: string }) {
  return <div className="statCell"><div className={`val ${tone}`}>{value}</div><div className="lbl">{label}</div></div>;
}
