import { universe } from "@/lib/copy/landing";
import { MONO_LABEL, SectionHeading, pad2 } from "./section-heading";

/** The universe as a funnel of three stages, each narrower than the last. */
export function UniverseSection() {
  return (
    <section className="px-6 py-12 border-t" style={{ borderColor: "var(--border-subtle)" }}>
      <div className="max-w-7xl mx-auto">
        <SectionHeading eyebrow={universe.eyebrow} title={universe.title} intro={universe.intro} />
        <ol className="grid gap-px md:grid-cols-3" style={{ background: "var(--border-subtle)" }}>
          {universe.stages.map((stage, index) => (
            <li
              key={stage.label}
              className="p-6"
              style={{ background: "#080b11", paddingRight: `${1.5 + index * 0.75}rem` }}
            >
              <span style={{ ...MONO_LABEL, color: "var(--accent-cyan)" }}>{pad2(index + 1)}</span>
              <p
                className="mt-2"
                style={{
                  fontFamily: "var(--font-display)",
                  fontSize: "clamp(1.6rem, 3vw, 2.2rem)",
                  fontWeight: 800,
                  letterSpacing: "-0.03em",
                  color: "var(--accent-amber)",
                }}
              >
                {stage.figure}
              </p>
              <h3 className="mt-1 text-base font-bold" style={{ fontFamily: "var(--font-display)", color: "var(--text-primary)" }}>
                {stage.label}
              </h3>
              <p className="mt-2 text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                {stage.note}
              </p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
