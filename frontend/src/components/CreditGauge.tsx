import { fmtInt } from "@/lib/format";
import { useCountUp } from "@/lib/motion";
import type { Credits } from "@/lib/types";
import { t, tk } from "@/lib/i18n";

export const UNLIMITED_NOTE = tk("Compte administrateur : votre consommation est suivie, mais aucun crédit n'est débité.");

/** Grand nombre qui défile jusqu'à sa valeur. */
export const Num = ({ value, className }: { value: number; className?: string }) => <span className={`ui-num ${className || ""}`}>{fmtInt(useCountUp(value))}</span>;

const HEX = "M50 4 L96 30.5 V83.5 L50 110 L4 83.5 V30.5 Z";

/** Hexagone rempli selon les crédits restants de l'abonnement ; au centre, tout ce qui est utilisable. */
export function CreditGauge({ credits, monthly }: { credits: Credits; monthly: number }) {
  const available = Math.max(credits.available, 0);
  const left = credits.unlimited ? 1 : monthly ? Math.min(1, Math.max(0, credits.monthly) / monthly) : 0;
  const shown = useCountUp(Math.round(left * 1000)) / 1000;
  return (
    <div className="ui-gauge">
      <svg viewBox="0 0 100 114" aria-hidden="true">
        <path className="ui-gauge-track" d={HEX} />
        {left > 0 && <path className="ui-gauge-fill" d={HEX} pathLength={1} strokeDasharray="1 1.2" strokeDashoffset={1 - shown} />}
      </svg>
      <div className="absolute inset-0 grid place-content-center text-center">
        {credits.unlimited ? (
          <>
            <span className="ui-num text-[32px]">{t("Illimités")}</span>
            <span className="mt-1 text-[13px] text-muted">{t("crédits")}</span>
          </>
        ) : (
          <>
            <Num value={available} className={available > 99_999 ? "text-[34px]" : "text-[50px]"} />
            <span className="mt-1 text-[13px] text-muted">{t("disponibles")}</span>
          </>
        )}
      </div>
    </div>
  );
}
