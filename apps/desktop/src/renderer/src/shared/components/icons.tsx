// 导航与折叠用 SVG 图标（从 App.tsx 抽出）。

export function AlbumIcon(): React.JSX.Element {
  return (
    <svg className="rail-icon" viewBox="0 0 24 24" aria-hidden="true">
      <path className="rail-icon-soft" d="M7 5.5h9.5a2 2 0 0 1 2 2v8.5" />
      <rect x="4.75" y="7.75" width="13" height="11" rx="2.2" />
      <path d="m7.8 16 2.55-2.7 2.15 2.15 1.6-1.7 2.1 2.25" />
      <circle cx="9.2" cy="11.1" r="1.05" />
    </svg>
  );
}

export function SelectionIcon(): React.JSX.Element {
  return (
    <svg className="rail-icon" viewBox="0 0 24 24" aria-hidden="true">
      <rect x="5" y="5" width="14" height="14" rx="2.4" />
      <path className="rail-icon-soft" d="M8.2 8.4h5.6" />
      <path d="m8.25 12.45 2.45 2.45 5.15-5.55" />
    </svg>
  );
}

export function SettingsIcon(): React.JSX.Element {
  return (
    <svg className="rail-icon" viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="3.1" />
      <path d="M12 2.6v2.3M12 19.1v2.3M21.4 12h-2.3M4.9 12H2.6M18.6 5.4l-1.6 1.6M7 17l-1.6 1.6M18.6 18.6 17 17M7 7 5.4 5.4" />
    </svg>
  );
}

export function PresetIcon(): React.JSX.Element {
  return (
    <svg className="rail-icon" viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="7.25" />
      <path d="M12 4.75v14.5M4.75 12h14.5" />
      <path
        className="rail-icon-soft"
        d="M6.9 6.9 17.1 17.1M17.1 6.9 6.9 17.1"
      />
      <circle cx="12" cy="12" r="2.35" />
    </svg>
  );
}

export function OverviewNavIcon(): React.JSX.Element {
  return (
    <svg className="nav-tree-icon" viewBox="0 0 24 24" aria-hidden="true">
      <rect x="5" y="5" width="6" height="6" rx="1.5" />
      <rect x="13" y="5" width="6" height="6" rx="1.5" />
      <rect x="5" y="13" width="6" height="6" rx="1.5" />
      <rect x="13" y="13" width="6" height="6" rx="1.5" />
    </svg>
  );
}

export function CategoryNavIcon(): React.JSX.Element {
  return (
    <svg className="nav-tree-icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M6 7.2 12 4l6 3.2-6 3.2-6-3.2Z" />
      <path d="M6 12 12 15.2 18 12" />
      <path d="M6 16.5 12 19.7l6-3.2" />
    </svg>
  );
}

export function ProblemNavIcon(): React.JSX.Element {
  return (
    <svg className="nav-tree-icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M12 5 4.8 18h14.4L12 5Z" />
      <path d="M12 9.5v4" />
      <path d="M12 16.8h.01" />
    </svg>
  );
}

export function DownBoldIcon(): React.JSX.Element {
  return (
    <svg className="fold-icon" viewBox="0 0 1024 1024" aria-hidden="true">
      <path d="M512 654.2 265.4 407.6a48 48 0 0 1 67.9-67.9L512 518.4l178.7-178.7a48 48 0 0 1 67.9 67.9L512 654.2Z" />
    </svg>
  );
}

export function UpBoldIcon(): React.JSX.Element {
  return (
    <svg className="fold-icon" viewBox="0 0 1024 1024" aria-hidden="true">
      <path d="M512 369.8 758.6 616.4a48 48 0 0 1-67.9 67.9L512 505.6 333.3 684.3a48 48 0 0 1-67.9-67.9L512 369.8Z" />
    </svg>
  );
}
