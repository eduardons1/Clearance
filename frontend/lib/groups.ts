const GROUP_LABEL: Record<string, string> = {
  "all-employees": "All employees",
  hr: "HR",
  finance: "Finance",
  engineering: "Engineering",
  leadership: "Leadership",
};

const GROUP_ORDER = ["all-employees", "hr", "finance", "engineering", "leadership"];

export function groupLabel(group: string): string {
  return GROUP_LABEL[group] ?? group;
}

export function groupsLabel(groups: string[]): string {
  const labels = GROUP_ORDER.filter((group) => groups.includes(group)).map(groupLabel);
  for (const group of groups) {
    if (!GROUP_ORDER.includes(group)) labels.push(groupLabel(group));
  }
  if (labels.length === 0) return "";
  if (labels.length === 1) return labels[0];
  if (labels.length === 2) return `${labels[0]} and ${labels[1]}`;
  return `${labels.slice(0, -1).join(", ")}, and ${labels[labels.length - 1]}`;
}

export function sortGroups(groups: string[]): string[] {
  return [...groups].sort((a, b) => {
    const left = GROUP_ORDER.indexOf(a);
    const right = GROUP_ORDER.indexOf(b);
    return (left === -1 ? 99 : left) - (right === -1 ? 99 : right);
  });
}
