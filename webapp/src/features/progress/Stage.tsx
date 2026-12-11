/**
 * The animation above the progress headline while a song renders: four scenes in the robot
 * brand (brand/Logo-Bot.png), one picked at random each time the screen mounts. They replace
 * the old level meter, which came from the retired HBD candle/meter identity.
 *
 * Every scene is decoration only (`aria-hidden`): the percentage and the stage headline beside
 * it are the accessible progress. Each scene shows `percent` in its own way (a ring, a lid, lit
 * letters, a tonearm) and loops a small idle motion so a slow stage never looks frozen.
 * `prefers-reduced-motion` stops the loops globally (styles/index.css).
 */
import type { CSSProperties, ReactElement } from "react";

import styles from "./Stage.module.css";

export type StageKind = "robot" | "gift" | "name" | "vinyl";

export const STAGE_KINDS: readonly StageKind[] = ["robot", "gift", "name", "vinyl"];

/**
 * A scene for this mount. The name scene needs a name to light up, so an order without one
 * draws from the other three. `random` is injectable for tests.
 */
export function pickStage(hasName: boolean, random: () => number = Math.random): StageKind {
  const pool = hasName ? STAGE_KINDS : STAGE_KINDS.filter((kind) => kind !== "name");
  return pool[Math.min(pool.length - 1, Math.floor(random() * pool.length))] ?? "robot";
}

export interface StageProps {
  readonly kind: StageKind;
  /** 0–100. */
  readonly percent: number;
  readonly name: string | null;
}

export function Stage({ kind, percent, name }: StageProps) {
  const p = Math.max(0, Math.min(100, percent));
  let scene: ReactElement;
  switch (kind) {
    case "robot":
      scene = <RobotScene percent={p} />;
      break;
    case "gift":
      scene = <GiftScene percent={p} />;
      break;
    case "name":
      scene = <NameScene percent={p} name={name ?? ""} />;
      break;
    case "vinyl":
      scene = <VinylScene percent={p} name={name} />;
      break;
  }
  return (
    <div className={styles["stage"]} data-stage={kind} aria-hidden="true">
      {scene}
    </div>
  );
}

/** A CSS custom property in an inline style. */
function vars(values: Record<string, string>): CSSProperties {
  return values;
}

function NoteIcon({ fill, size = 24 }: { readonly fill: string; readonly size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24">
      <path d="M9 18.5a3 3 0 1 1-2-2.83V4.2L19 2v12.2a3 3 0 1 1-2-2.83V6.4L9 7.9z" fill={fill} />
    </svg>
  );
}

function QuaverIcon({ fill, size = 22 }: { readonly fill: string; readonly size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24">
      <path d="M12 3v11.3A3.5 3.5 0 1 0 14 17.5V7h5V3z" fill={fill} />
    </svg>
  );
}

const RING_R = 122;
const RING_C = 2 * Math.PI * RING_R;

/** A — the logo's robot composing: bobbing, blinking, notes rising, a ring filling. */
function RobotScene({ percent }: { readonly percent: number }) {
  return (
    <div className={styles["robot"]}>
      <svg className={styles["ring"]} viewBox="0 0 260 260">
        <defs>
          <linearGradient id="stage-ring" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="var(--stage-sky)" />
            <stop offset="1" stopColor="var(--stage-royal)" />
          </linearGradient>
        </defs>
        <circle
          cx="130"
          cy="130"
          r={RING_R}
          fill="none"
          stroke="var(--stage-track)"
          strokeWidth="8"
        />
        <circle
          className={styles["ringFill"]}
          cx="130"
          cy="130"
          r={RING_R}
          fill="none"
          stroke="url(#stage-ring)"
          strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={RING_C}
          strokeDashoffset={RING_C * (1 - percent / 100)}
        />
      </svg>
      <div className={styles["halo"]}>
        <span
          className={styles["note"]}
          style={vars({
            "--dx": "-34px",
            "--rot": "-18deg",
            left: "46px",
            top: "70px",
          })}
        >
          <NoteIcon fill="var(--stage-gold)" size={26} />
        </span>
        <span
          className={styles["note"]}
          style={vars({
            "--dx": "30px",
            "--rot": "16deg",
            right: "44px",
            top: "60px",
            animationDelay: ".9s",
          })}
        >
          <QuaverIcon fill="var(--stage-royal)" />
        </span>
        <span
          className={styles["note"]}
          style={vars({
            "--dx": "8px",
            "--rot": "-10deg",
            left: "98px",
            top: "40px",
            animationDelay: "1.8s",
          })}
        >
          <NoteIcon fill="var(--stage-pink)" />
        </span>
        <svg className={styles["bob"]} width="150" height="150" viewBox="0 0 200 200">
          <line
            x1="100"
            y1="40"
            x2="100"
            y2="62"
            stroke="var(--stage-steel)"
            strokeWidth="5"
            strokeLinecap="round"
          />
          <circle className={styles["antenna"]} cx="100" cy="34" r="10" />
          <rect x="26" y="88" width="18" height="44" rx="9" fill="var(--stage-royal)" />
          <rect x="156" y="88" width="18" height="44" rx="9" fill="var(--stage-royal)" />
          <rect
            x="38"
            y="60"
            width="124"
            height="104"
            rx="44"
            fill="#ffffff"
            stroke="var(--stage-line)"
            strokeWidth="3"
          />
          <rect x="54" y="80" width="92" height="64" rx="30" fill="var(--stage-visor)" />
          <path
            className={styles["eye"]}
            d="M70 118 q11 -14 22 0"
            fill="none"
            stroke="var(--stage-eye)"
            strokeWidth="7"
            strokeLinecap="round"
          />
          <path
            className={styles["eye"]}
            d="M108 118 q11 -14 22 0"
            fill="none"
            stroke="var(--stage-eye)"
            strokeWidth="7"
            strokeLinecap="round"
          />
          <rect
            x="62"
            y="166"
            width="76"
            height="30"
            rx="15"
            fill="#ffffff"
            stroke="var(--stage-line)"
            strokeWidth="3"
          />
          <circle cx="100" cy="181" r="9" fill="var(--stage-sky)" />
          <path d="M95.5 181.5l9-4-2 8.5-2.6-2.4z" fill="#ffffff" />
        </svg>
      </div>
    </div>
  );
}

/** B — the logo's gift opening: the lid lifts with progress, light and notes escape. */
function GiftScene({ percent }: { readonly percent: number }) {
  const open = percent / 100;
  const bits: readonly {
    dx: string;
    rot: string;
    delay: string;
    icon: ReactElement;
  }[] = [
    {
      dx: "-70px",
      rot: "-30deg",
      delay: "0s",
      icon: <NoteIcon fill="var(--stage-royal)" size={22} />,
    },
    { dx: "64px", rot: "24deg", delay: ".5s", icon: <HeartIcon /> },
    {
      dx: "-24px",
      rot: "40deg",
      delay: "1s",
      icon: <NoteIcon fill="var(--stage-gold)" />,
    },
    {
      dx: "36px",
      rot: "-50deg",
      delay: "1.4s",
      icon: <Confetti fill="var(--stage-sky)" />,
    },
    {
      dx: "-50px",
      rot: "70deg",
      delay: "1.8s",
      icon: <Confetti fill="var(--stage-gold)" />,
    },
    {
      dx: "80px",
      rot: "90deg",
      delay: "2.2s",
      icon: <QuaverIcon fill="var(--stage-royal)" size={20} />,
    },
  ];
  return (
    <div className={styles["gift"]}>
      <div className={styles["giftGlow"]} style={{ opacity: 0.15 + open * 0.85 }} />
      {bits.map((bit) => (
        <span
          key={bit.delay}
          className={styles["bit"]}
          style={vars({
            "--dx": bit.dx,
            "--rot": bit.rot,
            animationDelay: bit.delay,
          })}
        >
          {bit.icon}
        </span>
      ))}
      <svg className={styles["wiggle"]} width="220" height="220" viewBox="0 0 220 220">
        <rect
          x="46"
          y="112"
          width="128"
          height="94"
          rx="12"
          fill="#ffffff"
          stroke="var(--stage-line)"
          strokeWidth="3"
        />
        <rect x="101" y="112" width="18" height="94" fill="var(--stage-gold)" />
        <rect x="46" y="112" width="128" height="10" fill="var(--stage-track)" />
        <g
          className={styles["lid"]}
          style={{
            transform: `translate(0px, ${String(-open * 34)}px) rotate(${String(-open * 14)}deg)`,
          }}
        >
          <rect
            x="38"
            y="86"
            width="144"
            height="30"
            rx="9"
            fill="#ffffff"
            stroke="var(--stage-line)"
            strokeWidth="3"
          />
          <rect x="101" y="86" width="18" height="30" fill="var(--stage-gold)" />
          <path
            d="M110 86c-10-22-38-24-38-8 0 10 20 10 38 8z"
            fill="var(--stage-gold-light)"
            stroke="var(--stage-gold-dark)"
            strokeWidth="2.5"
          />
          <path
            d="M110 86c10-22 38-24 38-8 0 10-20 10-38 8z"
            fill="var(--stage-gold-light)"
            stroke="var(--stage-gold-dark)"
            strokeWidth="2.5"
          />
          <circle cx="110" cy="85" r="7" fill="var(--stage-gold)" />
        </g>
      </svg>
    </div>
  );
}

function HeartIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24">
      <path
        d="M12 21s-7.5-4.6-9.6-9.2C.9 8.4 3 5 6.4 5c2 0 3.6 1.1 4.4 2.6h2.4C14 6.1 15.6 5 17.6 5 21 5 23.1 8.4 21.6 11.8 19.5 16.4 12 21 12 21z"
        fill="var(--stage-pink)"
      />
    </svg>
  );
}

function Confetti({ fill }: { readonly fill: string }) {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12">
      <rect x="2" y="2" width="8" height="4" rx="2" fill={fill} />
    </svg>
  );
}

const STAFF_NOTES: readonly (readonly [number, number])[] = [
  [30, 52],
  [80, 38],
  [130, 45],
  [180, 24],
  [230, 31],
  [280, 59],
];

/** C — the recipient's name on stage: letters light up gold in turn under scrolling notes. */
function NameScene({ percent, name }: { readonly percent: number; readonly name: string }) {
  const letters = Array.from(name);
  const lit = Math.ceil((letters.length * percent) / 100);
  // Long names shrink so they stay on one line inside the 342 px card.
  const size = letters.length <= 7 ? 52 : Math.max(26, Math.floor(364 / letters.length));
  return (
    <div className={styles["name"]}>
      <div className={styles["staffWindow"]}>
        <svg className={styles["staff"]} width="642" height="74" viewBox="0 0 642 74">
          <g stroke="rgb(255 255 255 / 22%)" strokeWidth="1.5">
            {[10, 24, 38, 52, 66].map((y) => (
              <line key={y} x1="0" y1={y} x2="642" y2={y} />
            ))}
          </g>
          <g fill="var(--stage-gold-light)">
            {[0, 300].flatMap((offset) =>
              STAFF_NOTES.map(([x, y]) => (
                <g key={`${String(offset)}-${String(x)}`}>
                  <ellipse cx={x + offset} cy={y} rx="7" ry="5.5" />
                  <rect x={x + offset + 5.5} y={y - 32} width="2.5" height="32" />
                </g>
              )),
            )}
          </g>
        </svg>
      </div>
      <div className={styles["letters"]} style={{ fontSize: `${String(size)}px` }}>
        {letters.map((ch, index) => (
          <span
            // Letters repeat ("Madina"), so the index is the identity.
            key={index}
            className={index < lit ? styles["letterLit"] : styles["letter"]}
            style={{ animationDelay: `${(index * 0.12).toFixed(2)}s` }}
          >
            {ch}
          </span>
        ))}
      </div>
      <div className={styles["mic"]}>
        <span className={styles["micRing"]} />
        <svg className={styles["micIcon"]} width="34" height="34" viewBox="0 0 34 34">
          <circle cx="17" cy="17" r="17" fill="var(--stage-gold-light)" />
          <rect x="13" y="8" width="8" height="13" rx="4" fill="var(--stage-visor)" />
          <path
            d="M10 17a7 7 0 0 0 14 0M17 24v3"
            fill="none"
            stroke="var(--stage-visor)"
            strokeWidth="2"
            strokeLinecap="round"
          />
        </svg>
      </div>
    </div>
  );
}

/** E — a record with the name on its gold label, the tonearm moving in with progress. */
function VinylScene({ percent, name }: { readonly percent: number; readonly name: string | null }) {
  const label = name !== null && name.length > 0 ? name : "Bayram";
  const labelSize = label.length <= 8 ? 19 : Math.max(11, Math.floor(152 / label.length));
  return (
    <div className={styles["vinyl"]}>
      <span
        className={styles["vinylNote"]}
        style={vars({ "--dx": "-26px", left: "40px", top: "40px" })}
      >
        <NoteIcon fill="var(--stage-gold)" size={22} />
      </span>
      <span
        className={styles["vinylNote"]}
        style={vars({
          "--dx": "-10px",
          left: "16px",
          top: "120px",
          animationDelay: "1.2s",
        })}
      >
        <QuaverIcon fill="var(--stage-royal)" size={18} />
      </span>
      <div className={styles["record"]}>
        <svg className={styles["spin"]} width="240" height="240" viewBox="0 0 240 240">
          <circle cx="120" cy="120" r="120" fill="var(--stage-visor)" />
          <g fill="none" stroke="rgb(255 255 255 / 7%)" strokeWidth="1.5">
            {[110, 100, 90, 80, 70, 62].map((r) => (
              <circle key={r} cx="120" cy="120" r={r} />
            ))}
          </g>
          <path
            d="M40 70 A100 100 0 0 1 120 20"
            fill="none"
            stroke="rgb(57 208 255 / 35%)"
            strokeWidth="10"
            strokeLinecap="round"
          />
          <path
            d="M200 170 A100 100 0 0 1 150 214"
            fill="none"
            stroke="rgb(255 255 255 / 12%)"
            strokeWidth="8"
            strokeLinecap="round"
          />
          <circle
            cx="120"
            cy="120"
            r="54"
            fill="var(--stage-gold-light)"
            stroke="var(--stage-gold)"
            strokeWidth="3"
          />
          <text
            x="120"
            y="112"
            textAnchor="middle"
            fontWeight="900"
            fontSize={labelSize}
            fill="var(--stage-ink)"
          >
            {label}
          </text>
          <text
            x="120"
            y="132"
            textAnchor="middle"
            fontWeight="800"
            fontSize="10"
            letterSpacing="1.5"
            fill="var(--stage-gold-ink)"
          >
            BAYRAM
          </text>
          <path
            d="M108 143 q6 -7 12 0 M120 143 q6 -7 12 0"
            fill="none"
            stroke="var(--stage-royal)"
            strokeWidth="3"
            strokeLinecap="round"
          />
          <circle cx="120" cy="120" r="4" fill="var(--stage-visor)" />
        </svg>
      </div>
      <svg className={styles["arm"]} width="120" height="200" viewBox="0 0 120 200">
        <g
          className={styles["armSwing"]}
          style={{ transform: `rotate(${String(4 + percent * 0.2)}deg)` }}
        >
          <path
            d="M84 30 L84 150 L56 182"
            fill="none"
            stroke="var(--stage-arm)"
            strokeWidth="6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <rect
            x="40"
            y="176"
            width="26"
            height="16"
            rx="4"
            fill="var(--stage-royal)"
            transform="rotate(-48 53 184)"
          />
        </g>
        <circle cx="84" cy="30" r="16" fill="#ffffff" stroke="var(--stage-track)" strokeWidth="3" />
        <circle cx="84" cy="30" r="6" fill="var(--stage-royal)" />
      </svg>
    </div>
  );
}
