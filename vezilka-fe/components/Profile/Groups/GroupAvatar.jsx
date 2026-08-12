import { Users } from "lucide-react";

// Round group avatar with a Users-icon fallback.
export default function GroupAvatar({ url, name, size = 40 }) {
  return (
    <span
      className="flex shrink-0 items-center justify-center overflow-hidden rounded-full bg-secondary"
      style={{ width: size, height: size }}
    >
      {url ? (
        // eslint-disable-next-line @next/next/no-img-element -- same-origin /media avatar
        <img src={url} alt={name || ""} className="h-full w-full object-cover" />
      ) : (
        <Users size={Math.round(size * 0.5)} className="text-muted-foreground" />
      )}
    </span>
  );
}
