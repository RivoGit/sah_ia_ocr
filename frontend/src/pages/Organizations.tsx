import clsx from "clsx";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, Crown, Lock, Mail, Pencil, Plus, Trash2, UserPlus } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtInt } from "@/lib/format";
import { plural, t, tk } from "@/lib/i18n";
import { Alert, HexMark, Loading, Modal, PageHeader, Spinner } from "@/components/ui";

interface Organization {
  id: string;
  name: string;
  created_at: string;
  documents: number;
  members: number;
  read_only: boolean;
}

type MemberStatus = "active" | "invited" | "suspended" | "over_limit";

interface Member {
  id: string;
  email: string;
  full_name: string;
  role: "owner" | "member";
  status: MemberStatus;
  organization_ids: string[];
  created_at: string;
}

interface Overview {
  enabled: boolean;
  seats: number;
  seats_used: number;
  organizations: Organization[];
  members: Member[];
}

interface Invitation {
  id: string;
  email: string;
  email_sent: boolean;
  url: string | null;
}

const STATUS: Record<MemberStatus, { label: string; style: string }> = {
  active: { label: tk("Actif"), style: "bg-ok/10 text-ok" },
  invited: { label: tk("Invitation en attente"), style: "bg-star/15 text-warn" },
  suspended: { label: tk("Suspendu"), style: "bg-surface text-muted" },
  over_limit: { label: tk("Bloqué : limite du plan"), style: "bg-flare/10 text-flare" },
};

/** Après chaque changement : la page, le sélecteur d'organisation et les droits de l'utilisateur connecté. */
function useRefresh() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["organizations"] });
    qc.invalidateQueries({ queryKey: ["me"] });
  };
}

function Buttons({ busy, disabled, label, danger, onClose }: { busy: boolean; disabled?: boolean; label: string; danger?: boolean; onClose: () => void }) {
  return (
    <div className="flex justify-end gap-2 pt-2">
      <button type="button" className="btn-secondary" onClick={onClose}>{t("Annuler")}</button>
      <button className={danger ? "btn-danger" : "btn-primary"} disabled={busy || disabled}>
        {busy && <Spinner />} {label}
      </button>
    </div>
  );
}

function OrganizationForm({ org, onClose }: { org: Organization | null; onClose: () => void }) {
  const refresh = useRefresh();
  const [name, setName] = useState(org?.name || "");
  const save = useMutation({
    mutationFn: () => api(org ? `/organizations/${org.id}` : "/organizations", { method: org ? "PATCH" : "POST", json: { name } }),
    onSuccess: () => {
      refresh();
      onClose();
    },
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }
  return (
    <Modal open onClose={onClose} title={org ? t("Renommer l'organisation") : t("Nouvelle organisation")}>
      <form className="space-y-4" onSubmit={submit}>
        {save.isError && <Alert tone="error">{(save.error as Error).message}</Alert>}
        <div>
          <label className="label" htmlFor="org-name">{t("Nom de l'organisation")}</label>
          <input id="org-name" className="input" autoFocus required maxLength={160} value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        {!org && <p className="text-sm font-light text-muted">{t("Ses documents, données et modèles sont séparés des autres organisations. Les crédits sont communs à tout votre compte.")}</p>}
        <Buttons busy={save.isPending} disabled={!name.trim()} label={org ? t("Enregistrer") : t("Créer l'organisation")} onClose={onClose} />
      </form>
    </Modal>
  );
}

function DeleteOrganization({ org, onClose }: { org: Organization; onClose: () => void }) {
  const refresh = useRefresh();
  const [confirm, setConfirm] = useState("");
  const remove = useMutation({
    mutationFn: () => api(`/organizations/${org.id}/delete`, { method: "POST", json: { confirm } }),
    onSuccess: () => {
      refresh();
      onClose();
    },
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    remove.mutate();
  }
  return (
    <Modal open onClose={onClose} title={t("Supprimer « {name} » ?", { name: org.name })}>
      <form className="space-y-4" onSubmit={submit}>
        <Alert tone="warning">
          {plural(org.documents, "{n} document, ses fichiers, ses données et les modèles de l'organisation seront effacés définitivement.", "{n} documents, leurs fichiers, leurs données et les modèles de l'organisation seront effacés définitivement.")}{" "}
          {t("Les utilisateurs perdent l'accès à cette organisation, mais leur compte reste.")}
        </Alert>
        {remove.isError && <Alert tone="error">{(remove.error as Error).message}</Alert>}
        <div>
          <label className="label" htmlFor="org-confirm">{t("Tapez {word} pour confirmer", { word: org.name })}</label>
          <input id="org-confirm" className="input" autoComplete="off" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        </div>
        <Buttons danger busy={remove.isPending} disabled={confirm.trim().toLowerCase() !== org.name.toLowerCase()} label={t("Supprimer définitivement")} onClose={onClose} />
      </form>
    </Modal>
  );
}

function MemberForm({ member, organizations, onClose, onInvited }: { member: Member | null; organizations: Organization[]; onClose: () => void; onInvited: (i: Invitation) => void }) {
  const refresh = useRefresh();
  const [email, setEmail] = useState("");
  const [name, setName] = useState(member?.full_name || "");
  const [ids, setIds] = useState<string[]>(member ? member.organization_ids : organizations.length === 1 ? [organizations[0].id] : []);
  const save = useMutation({
    mutationFn: async (): Promise<Invitation | null> => {
      const json = { full_name: name, organization_ids: ids };
      if (!member) return api<Invitation>("/organizations/members", { method: "POST", json: { email, ...json } });
      await api(`/organizations/members/${member.id}`, { method: "PATCH", json });
      return null;
    },
    onSuccess: (invitation) => {
      refresh();
      if (invitation) onInvited(invitation);
      else onClose();
    },
  });
  const toggle = (id: string) => setIds(ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id]);
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }
  return (
    <Modal open onClose={onClose} title={member ? t("Accès de {name}", { name: member.full_name || member.email }) : t("Ajouter un utilisateur")}>
      <form className="space-y-4" onSubmit={submit}>
        {save.isError && <Alert tone="error">{(save.error as Error).message}</Alert>}
        {!member && (
          <div>
            <label className="label" htmlFor="m-email">{t("E-mail")}</label>
            <input id="m-email" className="input" type="email" autoFocus autoComplete="off" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
        )}
        <div>
          <label className="label" htmlFor="m-name">{t("Nom complet")}</label>
          <input id="m-name" className="input" autoComplete="off" maxLength={160} value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <fieldset>
          <legend className="label">{t("Organisations que cet utilisateur peut voir")}</legend>
          <div className="max-h-56 divide-y divide-line overflow-y-auto rounded-sm border border-line">
            {organizations.map((o) => (
              <label key={o.id} className="flex cursor-pointer items-center gap-3 px-3.5 py-2.5 text-sm text-ink hover:bg-surface">
                <input type="checkbox" checked={ids.includes(o.id)} onChange={() => toggle(o.id)} className="accent-[rgb(var(--brand))]" />
                <span className="min-w-0 truncate">{o.name}</span>
              </label>
            ))}
          </div>
          <p className="mt-1.5 text-xs text-muted">{t("Il peut y importer, corriger et exporter des documents. Les autres organisations lui sont invisibles.")}</p>
        </fieldset>
        {!member && <p className="text-sm font-light text-muted">{t("Il choisira lui-même son mot de passe avec un lien d'invitation valable 7 jours.")}</p>}
        <Buttons busy={save.isPending} disabled={!member && !ids.length} label={member ? t("Enregistrer") : t("Créer l'invitation")} onClose={onClose} />
      </form>
    </Modal>
  );
}

function InvitationResult({ invitation, onClose }: { invitation: Invitation; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  const copy = () =>
    navigator.clipboard
      ?.writeText(invitation.url || "")
      .then(() => setCopied(true))
      .catch(() => undefined); // presse-papiers refusé : le lien reste sélectionnable
  return (
    <Modal open onClose={onClose} title={invitation.email_sent ? t("Invitation envoyée") : t("Lien d'invitation")}>
      {invitation.url ? (
        <div className="space-y-4">
          <p className="text-sm text-ink-soft">{t("Transmettez ce lien à {email} par un canal sûr. Il est valable 7 jours et ne sert qu'une fois.", { email: invitation.email })}</p>
          <div className="flex gap-2">
            <input className="input min-w-0 text-xs" readOnly value={invitation.url} onFocus={(e) => e.target.select()} aria-label={t("Lien d'invitation")} />
            <button className="btn-primary shrink-0" onClick={copy}>
              {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />} {copied ? t("Copié") : t("Copier")}
            </button>
          </div>
        </div>
      ) : (
        <Alert tone="success">{t("Un e-mail a été envoyé à {email}. Le lien est valable 7 jours.", { email: invitation.email })}</Alert>
      )}
    </Modal>
  );
}

type Dialog =
  | { kind: "org"; org: Organization | null }
  | { kind: "delete"; org: Organization }
  | { kind: "member"; member: Member | null }
  | { kind: "invitation"; invitation: Invitation };

export default function Organizations() {
  const { me, switchOrg } = useAuth();
  const refresh = useRefresh();
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [error, setError] = useState("");
  const { data, error: loadError } = useQuery({ queryKey: ["organizations"], queryFn: () => api<Overview>("/organizations") });
  const run = { onMutate: () => setError(""), onError: (e: Error) => setError(e.message) };

  const suspend = useMutation({
    mutationFn: (m: Member) => api(`/organizations/members/${m.id}`, { method: "PATCH", json: { suspended: m.status !== "suspended" } }),
    onSuccess: refresh,
    ...run,
  });
  const remove = useMutation({ mutationFn: (m: Member) => api(`/organizations/members/${m.id}`, { method: "DELETE" }), onSuccess: refresh, ...run });
  const resend = useMutation({
    mutationFn: (m: Member) => api<Invitation>(`/organizations/members/${m.id}/invite`, { method: "POST" }),
    onSuccess: (invitation) => setDialog({ kind: "invitation", invitation }),
    ...run,
  });

  if (loadError && !data) return <Alert tone="error">{(loadError as Error).message}</Alert>;
  if (!data)
    return (
      <Loading page />
    );
  const full = data.seats_used >= data.seats;
  const close = () => setDialog(null);
  const names = new Map(data.organizations.map((o) => [o.id, o.name]));

  return (
    <div>
      <PageHeader
        title={t("Organisations et utilisateurs")}
        subtitle={t("Séparez vos documents par organisation et choisissez qui peut voir chacune d'elles.")}
        actions={data.enabled && (
          <button className="btn-primary" onClick={() => setDialog({ kind: "org", org: null })}>
            <Plus className="h-4 w-4" /> {t("Nouvelle organisation")}
          </button>
        )}
      />
      {!data.enabled && (
        <div className="mb-6">
          <Alert tone="warning">
            {data.organizations.length > 1 || data.members.length > 1
              ? t("Votre plan ne comprend plus les organisations et les utilisateurs : seule la première organisation reste modifiable, les autres sont en lecture seule et les utilisateurs ajoutés n'ont plus accès. Rien n'est supprimé.")
              : t("Les organisations et les utilisateurs sont disponibles à partir du plan Pro.")}{" "}
            <Link to="/app/billing" className="link">{t("Voir les plans")}</Link>
          </Alert>
        </div>
      )}
      {error && <div className="mb-6"><Alert tone="error">{error}</Alert></div>}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {data.organizations.map((o) => {
          const current = o.id === me?.workspace?.id;
          return (
            <div key={o.id} className={clsx("card flex flex-col p-6", current && "border-brand/40 shadow-card")}>
              <div className="flex items-center gap-4">
                <HexMark name={o.name} on={current} />
                <div className="min-w-0 flex-1">
                  <h3 className="break-words text-[23px] leading-tight">{o.name}</h3>
                  <p className="mt-1 text-[13.5px] text-muted">
                    {plural(o.documents, "{n} document", "{n} documents")} · {o.members ? plural(o.members, "{n} utilisateur ajouté", "{n} utilisateurs ajoutés") : t("Vous seul")}
                  </p>
                </div>
                {o.read_only && <span className="badge shrink-0 bg-star/15 text-warn"><Lock className="h-3 w-3" /> {t("Lecture seule")}</span>}
              </div>
              <div className="mt-auto flex items-center gap-1 pt-4">
                {current ? (
                  <span className="badge bg-ok/10 text-ok"><Check className="h-3 w-3" /> {t("Organisation ouverte")}</span>
                ) : (
                  <button className="btn-ghost btn-sm" onClick={() => switchOrg(o.id)}>{t("Ouvrir")}</button>
                )}
                <span className="ml-auto" />
                {data.enabled && (
                  <button className="btn-ghost btn-sm" onClick={() => setDialog({ kind: "org", org: o })} title={t("Renommer")} aria-label={t("Renommer")}>
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                )}
                {data.organizations.length > 1 && (
                  <button className="btn-ghost btn-sm hover:text-flare" onClick={() => setDialog({ kind: "delete", org: o })} title={t("Supprimer")} aria-label={t("Supprimer")}>
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      <div className="mb-4 mt-12 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-[26px]">{t("Utilisateurs")}</h2>
          {data.enabled && (
            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-2">
              {data.seats <= 12 && <span className="flex gap-1" aria-hidden="true">{Array.from({ length: data.seats }, (_, k) => <span key={k} className={clsx("ui-hex ui-seat", k < data.seats_used && "is-on")} />)}</span>}
              <p className="text-[14.5px] font-light text-muted">{t("{used} sur {seats} avec votre plan {plan}, vous compris.", { used: fmtInt(data.seats_used), seats: fmtInt(data.seats), plan: me?.plan.name })}</p>
            </div>
          )}
        </div>
        {data.enabled && (
          <button className="btn-secondary" disabled={full} onClick={() => setDialog({ kind: "member", member: null })}>
            <UserPlus className="h-4 w-4" /> {t("Ajouter un utilisateur")}
          </button>
        )}
      </div>
      {data.enabled && full && (
        <div className="mb-4">
          <Alert tone="info">
            {t("Tous les utilisateurs de votre plan sont utilisés. Suspendez ou retirez un utilisateur pour libérer une place.")}{" "}
            {me?.plan.code === "pro" && <Link to="/app/billing" className="link">{t("Voir les plans")}</Link>}
          </Alert>
        </div>
      )}
      <div className="card ui-list divide-y divide-line">
        {data.members.map((m) => (
          <div key={m.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-4">
            <HexMark name={m.full_name || m.email} />
            <div className="min-w-0 flex-1 basis-64">
              <div className="flex flex-wrap items-center gap-2 text-[15px] text-ink">
                <span className="break-all">{m.full_name || m.email}</span>
                {m.role === "owner" ? (
                  <span className="badge bg-brand-50 text-brand"><Crown className="h-3 w-3" /> {t("Propriétaire")}</span>
                ) : (
                  <span className={clsx("badge", STATUS[m.status].style)}>{t(STATUS[m.status].label)}</span>
                )}
              </div>
              <div className="text-xs text-muted"><span className="break-all">{m.email}</span> · <span className="whitespace-nowrap">{t("ajouté le {date}", { date: fmtDate(m.created_at) })}</span></div>
            </div>
            <div className="flex min-w-0 flex-1 basis-48 flex-wrap gap-1.5">
              {m.role === "owner" ? (
                <span className="text-xs text-muted">{t("Toutes les organisations")}</span>
              ) : m.organization_ids.length ? (
                m.organization_ids.map((id) => (
                  <span key={id} className="badge max-w-full border border-line bg-canvas text-ink-soft"><span className="truncate">{names.get(id)}</span></span>
                ))
              ) : (
                <span className="text-xs text-warn">{t("Aucune organisation")}</span>
              )}
            </div>
            {m.role !== "owner" && (
              <div className="flex flex-wrap gap-1">
                <button className="btn-ghost btn-sm" onClick={() => setDialog({ kind: "member", member: m })}><Pencil className="h-3.5 w-3.5" /> {t("Accès")}</button>
                {m.status === "invited" && data.enabled && (
                  <button className="btn-ghost btn-sm" disabled={resend.isPending} onClick={() => resend.mutate(m)}><Mail className="h-3.5 w-3.5" /> {t("Nouveau lien")}</button>
                )}
                {(m.status !== "suspended" || data.enabled) && (
                  <button className="btn-ghost btn-sm" disabled={suspend.isPending} onClick={() => suspend.mutate(m)}>{m.status === "suspended" ? t("Réactiver") : t("Suspendre")}</button>
                )}
                <button
                  className="btn-ghost btn-sm hover:text-flare"
                  disabled={remove.isPending}
                  title={t("Retirer")}
                  aria-label={t("Retirer")}
                  onClick={() => confirm(t("Retirer {email} ? Son compte est supprimé ; ses documents restent dans vos organisations.", { email: m.email })) && remove.mutate(m)}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
          </div>
        ))}
      </div>

      {dialog?.kind === "org" && <OrganizationForm org={dialog.org} onClose={close} />}
      {dialog?.kind === "delete" && <DeleteOrganization org={dialog.org} onClose={close} />}
      {dialog?.kind === "member" && (
        <MemberForm member={dialog.member} organizations={data.organizations} onClose={close} onInvited={(invitation) => setDialog({ kind: "invitation", invitation })} />
      )}
      {dialog?.kind === "invitation" && <InvitationResult invitation={dialog.invitation} onClose={close} />}
    </div>
  );
}
