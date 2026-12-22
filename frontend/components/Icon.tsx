// The one icon set: 24 px grid, 1.5 px round strokes, drawn in the text color. Icons are
// decorative; the button or link around them carries the name.
const PATHS = {
  chat: "M4 11.5a8 8 0 1 1 3.6 6.7L4 19.5l1.2-3.6A8 8 0 0 1 4 11.5Z",
  document:
    "M13.5 4H7.5A1.5 1.5 0 0 0 6 5.5v13A1.5 1.5 0 0 0 7.5 20h9a1.5 1.5 0 0 0 1.5-1.5v-10L13.5 4Zm0 0v4.5H18",
  people:
    "M3.5 19a5.5 5.5 0 0 1 11 0M9 11.5a3.25 3.25 0 1 0 0-6.5 3.25 3.25 0 0 0 0 6.5M16 5.3a3.25 3.25 0 0 1 0 5.9M17.5 14.2a5.5 5.5 0 0 1 3 4.8",
  menu: "M4.5 7h15M4.5 12h15M4.5 17h15",
  close: "M6.5 6.5l11 11M17.5 6.5l-11 11",
  search: "M11 17a6 6 0 1 0 0-12 6 6 0 0 0 0 12ZM15.5 15.5l4 4",
  upload: "M12 15.5V5M8 9l4-4 4 4M5 15.5v2A1.5 1.5 0 0 0 6.5 19h11a1.5 1.5 0 0 0 1.5-1.5v-2",
  trash: "M5 7h14M9.5 7V5h5v2M7 7l.8 12h8.4L17 7M10.5 10.5v5M13.5 10.5v5",
  send: "M12 18.5v-13M6.5 11 12 5.5l5.5 5.5",
  stop: "M8 8h8v8H8z",
  signOut: "M10 5H6.5A1.5 1.5 0 0 0 5 6.5v11A1.5 1.5 0 0 0 6.5 19H10M14.5 8l4 4-4 4M18.5 12H10",
};

export default function Icon({ name, size = 20 }: { name: keyof typeof PATHS; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
