import { Lock, Moon } from "lucide-react";
import type { Tile } from "@/lib/tiles";
import s from "./Hero.module.css";

function Bands({ rows }: { rows: { name: string; sleep: [string, string][] }[] }) {
  // 10 PM to 10 AM, one row per teammate; the bar is their sleep.
  const start = 22 * 60;
  const span = 12 * 60;
  const pos = (hhmm: string) => {
    const [h, m] = hhmm.split(":").map(Number);
    let t = h * 60 + m - start;
    if (t < 0) t += 1440;
    return Math.min(1, Math.max(0, t / span));
  };
  return (
    <div className={s.bands} aria-label="When each teammate sleeps">
      {rows.map((r) => (
        <div key={r.name} className={s.bandRow}>
          <span>{r.name}</span>
          <i>
            {r.sleep.map(([a, b]) => (
              <b key={a} style={{ left: `${pos(a) * 100}%`, width: `${(pos(b) - pos(a)) * 100}%` }} />
            ))}
          </i>
        </div>
      ))}
    </div>
  );
}

export default function TileView({ tile }: { tile: Tile }) {
  switch (tile.kind) {
    case "clock":
      return (
        <div className={`${s.t} ${s.paper} ${s.clock}`}>
          <span className={s.clockTime}>{tile.time}</span>
          <span className={s.meta}>{tile.day}</span>
          <span className={s.meta}>Demo at 9:00 AM</span>
        </div>
      );
    case "person":
      return (
        <div className={`${s.t} ${s.dark}`}>
          <p className={s.personText}>{tile.text}</p>
          <span className={s.meta}>
            {tile.who}, {tile.time}
          </span>
        </div>
      );
    case "agent":
      return (
        <div className={`${s.t} ${s.dark}`}>
          <span className={s.meta}>{tile.who}</span>
          <p className={s.agentText}>{tile.text}</p>
        </div>
      );
    case "asleep":
      return (
        <div className={`${s.t} ${s.paper} ${s.asleep}`}>
          <Moon size={18} strokeWidth={1.5} aria-hidden="true" />
          <strong>{tile.who}</strong>
          <span className={s.meta}>Asleep until {tile.until}</span>
        </div>
      );
    case "quote":
      return (
        <div className={`${s.t} ${s.paper}`}>
          <p className={s.quote}>{tile.text}</p>
          <span className={s.source}>{tile.source}</span>
        </div>
      );
    case "locked":
      return (
        <div className={`${s.t} ${s.dark} ${s.locked}`}>
          <Lock size={18} strokeWidth={1.5} aria-hidden="true" />
          <code>{tile.path}</code>
          <span className={s.meta}>Never leaves {tile.who}&apos;s laptop</span>
        </div>
      );
    case "held":
      return (
        <div className={`${s.t} ${s.paper}`}>
          <code className={s.path}>{tile.path}</code>
          <span className={s.stamp}>Held until {tile.until}</span>
        </div>
      );
    case "diff":
      return (
        <div className={`${s.t} ${s.dark} ${s.diff}`}>
          <span className={s.meta}>
            {tile.path} <b className={s.plus}>+{tile.added}</b> <b className={s.minus}>-{tile.removed}</b>
          </span>
          <pre>
            {tile.lines.map((l, i) => (
              <span key={i} data-sign={l[0]}>
                {l.replace(/^([+-])\s+/, "$1 ")}
                {"\n"}
              </span>
            ))}
          </pre>
        </div>
      );
    case "ping":
      return (
        <div className={`${s.t} ${s.pop}`}>
          <span className={s.meta}>
            {tile.who}&apos;s phone, {tile.time}
          </span>
          <p className={s.pingText}>{tile.text}</p>
        </div>
      );
    case "routed":
      return (
        <div className={`${s.t} ${s.paper} ${s.routed}`}>
          <span className={s.dots} aria-hidden="true">
            {Array.from({ length: tile.team }, (_, i) => (
              <i key={i} data-on={i < tile.to.length ? "" : undefined} />
            ))}
          </span>
          <span>Sent to {tile.to.join(", ").replace(/, ([^,]+)$/, " and $1")}</span>
          <span className={s.meta}>
            {tile.to.length} of {tile.team - 1} teammates
          </span>
        </div>
      );
    case "conflict":
      return (
        <div className={`${s.t} ${s.dark}`}>
          <span className={s.meta}>Same lines</span>
          <p className={s.agentText}>{tile.text}</p>
        </div>
      );
    case "slot":
      return (
        <div className={`${s.t} ${s.paper}`}>
          <span className={s.slotWhen}>{tile.when}</span>
          <span className={s.meta}>{tile.with}</span>
        </div>
      );
    case "receipt":
      return (
        <div className={`${s.t} ${s.paper} ${s.receipt}`}>
          <span className={s.meta}>While you slept</span>
          <ul>
            {tile.lines.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </div>
      );
    case "approve":
      return (
        <div className={`${s.t} ${s.dark} ${s.approve}`}>
          <span className={s.meta}>Omar, 7:00 AM</span>
          <span className={s.fakeBtn} data-pop="">
            {tile.label}
          </span>
          <span className={s.fakeBtn}>{tile.other}</span>
        </div>
      );
    case "bands":
      return (
        <div className={`${s.t} ${s.paper}`}>
          <Bands rows={tile.rows} />
        </div>
      );
  }
}
