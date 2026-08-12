import { Facebook, Globe, Instagram, Linkedin, Youtube } from "lucide-react";

// Single source of truth for off-platform links. Order is fixed so the
// row reads the same on every surface that mounts SocialLinks.
const LINKS = [
  { label: "LinkedIn",  href: "https://mk.linkedin.com/company/vezilka",                          Icon: Linkedin  },
  { label: "Instagram", href: "https://www.instagram.com/vezilka_ai/",                            Icon: Instagram },
  { label: "Facebook",  href: "https://www.facebook.com/profile.php?id=61589023154284",           Icon: Facebook  },
  { label: "YouTube",   href: "https://www.youtube.com/@vezilka_ai",                              Icon: Youtube   },
  { label: "vezilka.ai", href: "https://vezilka.ai/",                                             Icon: Globe     },
];

/**
 * Subtle row of icon-only links to off-platform Vezilka surfaces.
 * Used on /contact (header) and in the Footer (brand column).
 *
 * Visual contract:
 *   - icon-only, no labels (aria-label carries the name)
 *   - text-muted-foreground -> hover:text-primary, matching footer links
 *   - rel="noopener noreferrer" + target="_blank" - these are off-platform
 */
export default function SocialLinks({ size = 18, gap = "gap-4", className = "" }) {
  return (
    <div className={`flex flex-wrap items-center ${gap} ${className}`}>
      {LINKS.map(({ label, href, Icon }) => (
        <a
          key={label}
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={label}
          className="text-muted-foreground hover:text-primary transition-colors"
        >
          <Icon size={size} />
        </a>
      ))}
    </div>
  );
}
