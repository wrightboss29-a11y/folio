
// Mirrors the handlers in App.tsx (section keys, search) and the alert inbox (j/k/e/s).
export const SHORTCUT_GROUPS: { title: string; rows: [string, string][] }[] = [
  { title: 'Go to', rows: [['O', 'Overview'], ['W', 'Watchlists'], ['P', 'Portfolio'], ['E', 'Events'], ['A', 'Alerts'], ['N', 'News'], ['R', 'Reports'], ['I', 'Analysis']] },
  { title: 'Anywhere', rows: [['Ctrl / ⌘ K', 'Search companies, sections and actions'], ['?', 'Show this list'], ['Esc', 'Close a window']] },
  { title: 'News list (after clicking into the list)', rows: [['J / K', 'Next / previous story'], ['O', 'Open the story'], ['S', 'Save or unsave'], ['M', 'Mark read or unread (when read marks are available)']] },
  { title: 'Alert inbox', rows: [['J / K', 'Next / previous alert'], ['E', 'Mark selected read or unread'], ['S', 'Snooze selected for 1 hour']] },
];

export default function ShortcutHelp() {
  return <div className="shortcut-help">{SHORTCUT_GROUPS.map(group => <section key={group.title}><h3>{group.title}</h3><dl>{group.rows.map(([key, label]) => <div key={key}><dt><kbd>{key}</kbd></dt><dd>{label}</dd></div>)}</dl></section>)}</div>;
}
