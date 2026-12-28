import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDate, fmtInt } from "@/lib/format";
import { t, tk } from "@/lib/i18n";
import { Spinner } from "@/components/ui";

interface AuditRow {
  id: number;
  created_at: string;
  action: string;
  label: string;
  actor_email: string;
  target_type: string;
  target_id: string;
  ip: string;
  user_agent: string;
  details: Record<string, unknown>;
}

const CATEGORIES = [
  { value: "", label: tk("Toutes les actions") },
  { value: "auth.", label: tk("Connexions et comptes") },
  { value: "admin.", label: tk("Actions des administrateurs") },
  { value: "system.", label: tk("Actions automatiques") },
  { value: "data.", label: tk("Exports de données") },
  { value: "document.", label: tk("Suppressions de documents") },
  { value: "billing.", label: tk("Abonnements et achats") },
];
const PAGE = 50;
const ALERT = new Set(["auth.login_failed", "auth.login_locked", "auth.session_reuse"]);

function details(d: Record<string, unknown>): string {
  return Object.entries(d || {})
    .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
    .join(" · ");
}

export default function AdminAudit() {
  const [action, setAction] = useState("");
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const { data, isFetching } = useQuery({
    queryKey: ["admin", "audit", action, search, page],
    queryFn: () =>
      api<{ total: number; items: AuditRow[] }>(
        `/admin/audit?${new URLSearchParams({ action, q: search, limit: String(PAGE), offset: String(page * PAGE) })}`,
      ),
    placeholderData: keepPreviousData,
  });
  const pages = Math.max(1, Math.ceil((data?.total || 0) / PAGE));

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <select className="input w-auto" aria-label={t("Type d'action")} value={action} onChange={(e) => { setAction(e.target.value); setPage(0); }}>
          {CATEGORIES.map((c) => <option key={c.value} value={c.value}>{t(c.label)}</option>)}
        </select>
        <form className="relative" onSubmit={(e) => { e.preventDefault(); setSearch(q.trim()); setPage(0); }}>
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
          <input className="input w-72 pl-9" placeholder={t("E-mail, adresse IP ou identifiant…")} value={q} onChange={(e) => setQ(e.target.value)} />
        </form>
        {isFetching && <Spinner />}
        <span className="ml-auto text-sm text-muted">{t("{n} événements", { n: fmtInt(data?.total || 0) })}</span>
      </div>
      <div className="card overflow-x-auto">
        <table className="ui-table w-full text-sm">
          <thead className="border-b border-line text-left text-[13px] text-muted">
            <tr>
              <th className="px-4 py-3 font-normal">{t("Date")}</th>
              <th className="px-4 py-3 font-normal">{t("Action")}</th>
              <th className="px-4 py-3 font-normal">{t("Utilisateur")}</th>
              <th className="px-4 py-3 font-normal">{t("Adresse IP")}</th>
              <th className="px-4 py-3 font-normal">{t("Détails")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {data?.items.length === 0 && (
              <tr><td colSpan={5} className="px-4 py-6 text-center text-muted">{t("Aucun événement.")}</td></tr>
            )}
            {data?.items.map((r) => (
              <tr key={r.id} className="align-top">
                <td className="whitespace-nowrap px-4 py-2.5 tabular-nums text-ink-soft">{fmtDate(r.created_at, true)}</td>
                <td className={ALERT.has(r.action) ? "px-4 py-2.5 font-normal text-flare" : "px-4 py-2.5 text-ink"}>{r.label}</td>
                <td className="px-4 py-2.5 text-ink-soft">{r.actor_email || "—"}</td>
                <td className="whitespace-nowrap px-4 py-2.5 text-ink-soft" title={r.user_agent}>{r.ip || "—"}</td>
                <td className="max-w-[460px] break-words px-4 py-2.5 text-xs text-muted">{details(r.details)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-4 flex items-center justify-end gap-2 text-sm text-muted">
        <span>{t("Page {p} sur {n}", { p: page + 1, n: pages })}</span>
        <button className="btn-ghost p-2" aria-label={t("Page précédente")} disabled={page === 0} onClick={() => setPage(page - 1)}>
          <ChevronLeft className="h-4 w-4" />
        </button>
        <button className="btn-ghost p-2" aria-label={t("Page suivante")} disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
