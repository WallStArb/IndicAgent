import Link from "next/link";
import { atomicCopy } from "@/lib/copy/landing";
import { MONO_LABEL } from "@/components/landing/section-heading";

export default function FeaturesPage() {
  return (
    <main className="px-6 py-12">
      <div className="max-w-2xl mx-auto">
        <Link href="/" className="text-xs" style={{ color: "var(--accent-cyan)" }}>
          Back
        </Link>
        <p className="mt-8" style={{ ...MONO_LABEL, color: "var(--accent-cyan)" }}>
          {atomicCopy.eyebrow}
        </p>
        <h1 className="mt-2 text-3xl font-bold leading-tight" style={{ fontFamily: "var(--font-display)", color: "var(--text-primary)" }}>
          {atomicCopy.title}
        </h1>
        <p className="mt-4 text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
          {atomicCopy.intro}
        </p>

        <h2 className="mt-10" style={MONO_LABEL}>
          How a feature is built
        </h2>
        <ul className="mt-2">
          {atomicCopy.built.map((item) => (
            <li key={item.name} className="border-t py-3" style={{ borderColor: "var(--border-subtle)" }}>
              <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                {item.name}
              </p>
              <p className="mt-0.5 text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                {item.body}
              </p>
            </li>
          ))}
        </ul>

        <h2 className="mt-10" style={MONO_LABEL}>
          What a feature measures
        </h2>
        <ul className="mt-2">
          {atomicCopy.groups.map((group) => (
            <li key={group.name} className="border-t py-4" style={{ borderColor: "var(--border-subtle)" }}>
              <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                {group.name}
              </p>
              <p className="mt-0.5 text-xs font-medium" style={{ color: "var(--accent-amber)" }}>
                {group.line}
              </p>
              <p className="mt-2 text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                {group.detail}
              </p>
            </li>
          ))}
        </ul>
        <p className="mt-8 text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
          {atomicCopy.detailFoot}
        </p>
      </div>
    </main>
  );
}
