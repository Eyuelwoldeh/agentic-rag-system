"use client";

import { Activity } from "lucide-react";
import { useEffect, useState } from "react";
import { EmptyState, Page, PageHeader, Panel, Skeleton, useUI } from "@/components/ui";
import { apiJson } from "@/lib/api";

type Metrics = {
  days: number; questions: number; error_rate: number | null; latency_p50_ms: number | null; latency_p95_ms: number | null;
  decode_tokens_per_s_p50: number | null; feedback: { up: number; down: number };
  per_day: { day: string; questions: number; errors: number; users: number }[];
  weekly_users: { week: string; users: number }[];
  by_model: { model: string; questions: number; latency_p50_ms: number | null; decode_tokens_per_s_p50: number | null }[];
};

const secs = (ms: number | null) => (ms == null ? "–" : `${(ms / 1000).toFixed(1)} s`);
const RANGES = [7, 30, 90];

/** Service health from our own anonymous usage events: volume, people, speed, errors. No question text is stored. */
export default function ServiceMetrics() {
  const { toast } = useUI();
  const [days, setDays] = useState(30);
  const [m, setM] = useState<Metrics | null>(null);
  useEffect(() => {
    apiJson<Metrics>(`/api/admin/metrics?days=${days}`).then(setM).catch((e) => toast(e.message, "error"));
  }, [days, toast]);

  const week = m?.weekly_users.at(-1)?.users ?? 0;
  const rated = m ? m.feedback.up + m.feedback.down : 0;
  const tiles = m && [
    { label: "Questions", value: m.questions.toLocaleString(), note: `last ${m.days} days` },
    { label: "People this week", value: week.toLocaleString(), note: "distinct, anonymized" },
    { label: "Latency p50 / p95", value: `${secs(m.latency_p50_ms)} / ${secs(m.latency_p95_ms)}`, note: "question to finished answer" },
    { label: "Model speed", value: m.decode_tokens_per_s_p50 == null ? "–" : `${m.decode_tokens_per_s_p50} tok/s`, note: "median generation rate" },
    { label: "Error rate", value: m.error_rate == null ? "–" : `${(m.error_rate * 100).toFixed(1)}%`, note: "questions that failed" },
    { label: "Helpful", value: rated ? `${Math.round((m.feedback.up / rated) * 100)}%` : "–", note: `${rated} rated` },
  ];

  return (
    <>
      <PageHeader title="Service metrics" description="Volume, speed and errors from anonymous usage events. Question and answer text is never recorded here."
        actions={
          <div className="flex rounded border border-line bg-panel p-0.5 text-sm">
            {RANGES.map((d) => (
              <button key={d} onClick={() => setDays(d)} className={`rounded px-3 py-1 ${d === days ? "bg-selected font-medium text-accent" : "text-text2 hover:bg-hover"}`}>{d} days</button>
            ))}
          </div>
        } />
      <Page>
        {!m ? <Skeleton className="h-28" /> : !m.questions ? (
          <EmptyState icon={<Activity className="h-6 w-6" />} title="No questions yet" body="Numbers appear here as people use the assistant." />
        ) : (
          <>
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-3">
              {tiles!.map((t) => (
                <div key={t.label} className="rounded-md border border-line bg-panel p-4 shadow-raised">
                  <p className="text-xs font-medium text-text2">{t.label}</p>
                  <p className="mt-1 text-2xl font-semibold tabular-nums">{t.value}</p>
                  <p className="mt-0.5 text-xs text-muted">{t.note}</p>
                </div>
              ))}
            </div>
            <Panel flush title="By model">
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-text2"><tr className="border-b border-line">
                  <th className="px-4 py-2 font-medium">Model</th><th className="px-4 py-2 text-right font-medium">Questions</th>
                  <th className="px-4 py-2 text-right font-medium">Latency p50</th><th className="px-4 py-2 text-right font-medium">Generation speed</th></tr></thead>
                <tbody>{m.by_model.map((r) => (
                  <tr key={r.model} className="border-b border-line last:border-0">
                    <td className="px-4 py-2 font-mono text-xs">{r.model}</td><td className="px-4 py-2 text-right tabular-nums">{r.questions}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{secs(r.latency_p50_ms)}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{r.decode_tokens_per_s_p50 == null ? "–" : `${r.decode_tokens_per_s_p50} tok/s`}</td>
                  </tr>))}</tbody>
              </table>
            </Panel>
            <Panel flush title="By day">
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-text2"><tr className="border-b border-line">
                  <th className="px-4 py-2 font-medium">Day</th><th className="px-4 py-2 text-right font-medium">Questions</th>
                  <th className="px-4 py-2 text-right font-medium">People</th><th className="px-4 py-2 text-right font-medium">Errors</th></tr></thead>
                <tbody>{[...m.per_day].reverse().map((d) => (
                  <tr key={d.day} className="border-b border-line last:border-0">
                    <td className="px-4 py-2">{new Date(`${d.day}T00:00`).toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" })}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{d.questions}</td><td className="px-4 py-2 text-right tabular-nums">{d.users}</td>
                    <td className={`px-4 py-2 text-right tabular-nums ${d.errors ? "text-bad" : ""}`}>{d.errors}</td>
                  </tr>))}</tbody>
              </table>
            </Panel>
          </>
        )}
      </Page>
    </>
  );
}
