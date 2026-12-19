// Demo identities are job titles; the welcome line addresses the person by that role.
const ROLE_LABEL: Record<string, string> = {
  analyst: "Analyst",
  hr: "HR Manager",
  director: "Director",
};

export function roleLabel(id: string, fallback: string): string {
  return ROLE_LABEL[id] ?? fallback;
}

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}
