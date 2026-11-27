'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';

// Faculty navigation: a quiet column on desktop, a scrolling row on phones.
interface SidebarLink {
  href: string;
  label: string;
}

export default function Sidebar({ links }: { links: SidebarLink[] }) {
  const pathname = usePathname();
  return (
    <aside className="shrink-0 border-b border-line bg-surface md:min-h-[calc(100dvh-56px)] md:w-60 md:border-b-0 md:border-r">
      <ul className="flex gap-1 overflow-x-auto p-2 md:sticky md:top-14 md:flex-col md:p-3">
        {links.map((link) => {
          const active = pathname === link.href;
          return (
            <li key={link.href} className="shrink-0">
              <Link
                href={link.href}
                aria-current={active ? 'page' : undefined}
                className={`block whitespace-nowrap rounded-lg px-3 py-2 text-sm font-semibold ${active ? 'bg-brand-soft text-brand-strong' : 'text-ink-soft hover:bg-paper hover:text-ink'}`}
              >
                {link.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </aside>
  );
}
