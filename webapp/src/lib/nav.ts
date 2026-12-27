import {
  BarChart3,
  Database,
  Inbox,
  Languages,
  Library,
  Settings as SettingsIcon,
  type LucideIcon,
} from "lucide-vue-next"

/**
 * Single source of truth for primary navigation.
 *
 * The revamp collapsed twelve top-level items to five (Bangla joined
 * later as the sixth): operational
 * surfaces (scrapers, scoring, schedule, logs, setup) live under
 * Settings tabs, and catalog search is reached from the Queue's
 * "Add book" flow instead of occupying a nav slot. Desktop sidebar,
 * mobile bottom nav and mobile header title all read from here so
 * they can never drift apart again.
 */
export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
}

export const NAV_ITEMS: NavItem[] = [
  { to: "/dashboard", label: "Home", icon: BarChart3 },
  { to: "/queue", label: "Queue", icon: Inbox },
  { to: "/sources", label: "Sources", icon: Database },
  { to: "/library", label: "Library", icon: Library },
  { to: "/bengali", label: "Bangla", icon: Languages },
  { to: "/settings", label: "Settings", icon: SettingsIcon },
]

/** Titles for routes that are not primary nav items. */
const EXTRA_TITLES: Record<string, string> = {
  "/search": "Add book",
}

export function titleForPath(path: string): string {
  if (path.startsWith("/book/")) return "Book"
  const nav = NAV_ITEMS.find((item) => item.to === path)
  return nav?.label ?? EXTRA_TITLES[path] ?? "biblichor"
}
