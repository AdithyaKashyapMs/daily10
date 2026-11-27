import Icon, { type IconName } from "./Icon";

// Illustration tile for empty states, card headers and results: a line icon on a soft
// tinted square. It replaced the cartoon mascot; the name and props are kept so pages
// didn't need rewriting.

export type SnappyPose =
  | "wave"
  | "camera"
  | "selfie"
  | "search"
  | "celebrate"
  | "confused"
  | "photo"
  | "shield"
  | "sad"
  | "book"
  | "papers"
  | "pencil"
  | "fire";

const POSES: Record<SnappyPose, { icon: IconName; tint: string; color: string }> = {
  wave: { icon: "smile", tint: "bg-brand-soft", color: "text-brand" },
  camera: { icon: "camera", tint: "bg-sky-soft", color: "text-sky" },
  selfie: { icon: "camera", tint: "bg-sky-soft", color: "text-sky" },
  photo: { icon: "camera", tint: "bg-sky-soft", color: "text-sky" },
  search: { icon: "search", tint: "bg-sky-soft", color: "text-sky" },
  celebrate: { icon: "trophy", tint: "bg-mint-soft", color: "text-mint" },
  confused: { icon: "help", tint: "bg-sun-soft", color: "text-sun" },
  shield: { icon: "shield", tint: "bg-mint-soft", color: "text-mint" },
  sad: { icon: "sad", tint: "bg-tomato-soft", color: "text-tomato" },
  book: { icon: "book", tint: "bg-brand-soft", color: "text-brand" },
  papers: { icon: "papers", tint: "bg-sky-soft", color: "text-sky" },
  pencil: { icon: "pencil", tint: "bg-plum-soft", color: "text-plum" },
  fire: { icon: "fire", tint: "bg-sun-soft", color: "text-sun" },
};

interface SnappyProps {
  pose?: SnappyPose;
  /** Size the old mascot was drawn at; the tile scales down from it. */
  size?: number;
  className?: string;
  /** Kept for compatibility; tiles don't animate. */
  bob?: boolean;
  /** Accessible description; omit for decorative use. */
  label?: string;
}

export default function Snappy({ pose = "wave", size = 140, className = "", label }: SnappyProps) {
  const p = POSES[pose];
  const box = Math.round(Math.min(88, Math.max(40, size * 0.5)));
  return (
    <span
      className={`inline-grid shrink-0 place-items-center rounded-2xl ring-1 ring-inset ring-ink/5 ${p.tint} ${p.color} ${className}`}
      style={{ width: box, height: box }}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    >
      <Icon name={p.icon} size={Math.round(box * 0.5)} />
    </span>
  );
}

/** The Daily 10 mark, for the logo. */
export function SnappyHead({ size = 32, className = "" }: { size?: number; className?: string }) {
  return (
    <span className={`inline-grid shrink-0 place-items-center rounded-[9px] bg-brand font-semibold text-white ${className}`}
      style={{ width: size, height: size, fontSize: size * 0.42, letterSpacing: "-0.04em" }} aria-hidden>
      10
    </span>
  );
}
