"use client";

import Link from "next/link";
import { useState } from "react";

/**
 * Drop-in for next/link that disables viewport-based prefetch and
 * only warms the route on hover or focus. Use for grids of
 * "maybe-click-one" cards where prefetching all of them upfront is
 * mostly wasted bandwidth.
 *
 * Pattern lifted from Next 16's own prefetching guide
 * (node_modules/next/dist/docs/01-app/02-guides/prefetching.md
 * §"Hover-triggered prefetch"). prefetch={false} until intent is
 * shown; then prefetch={null} (Next's default) restores the normal
 * PPR-strategy prefetch.
 */
export default function HoverPrefetchLink({ href, children, ...rest }) {
  const [active, setActive] = useState(false);
  return (
    <Link
      href={href}
      prefetch={active ? null : false}
      onMouseEnter={() => setActive(true)}
      onFocus={() => setActive(true)}
      {...rest}
    >
      {children}
    </Link>
  );
}
