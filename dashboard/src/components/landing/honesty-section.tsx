import { originCopy, wrongCopy } from "@/lib/copy/landing";
import { MONO_LABEL, SectionHeading } from "./section-heading";

/** How the work could be wrong, and why the method replaced the first version's theories. */
export function HonestySection() {
  return (
    <section className="px-6 py-12 border-t" style={{ borderColor: "var(--border-subtle)" }}>
      <div className="max-w-7xl mx-auto grid gap-12 lg:grid-cols-2">
        <div>
          <SectionHeading eyebrow={wrongCopy.eyebrow} title={wrongCopy.title} intro={wrongCopy.intro} accent="var(--accent-amber)" />
          <ol>
            {wrongCopy.items.map((item) => (
              <li key={item.name} className="border-t py-3" style={{ borderColor: "var(--border-subtle)" }}>
                <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                  {item.name}
                </p>
                <p className="mt-0.5 text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  {item.body}
                </p>
              </li>
            ))}
          </ol>
        </div>
        <div>
          <SectionHeading eyebrow={originCopy.eyebrow} title={originCopy.title} />
          <div className="flex flex-col gap-3">
            {originCopy.body.map((paragraph) => (
              <p key={paragraph} className="text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                {paragraph}
              </p>
            ))}
          </div>
          <p className="mt-6" style={{ ...MONO_LABEL, color: "var(--text-muted)" }}>
            Measure first, then believe
          </p>
        </div>
      </div>
    </section>
  );
}
