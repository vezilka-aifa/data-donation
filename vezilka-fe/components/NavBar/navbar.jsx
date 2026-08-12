"use client";

import { useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Menu, X, LogOut, User } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";
import { Button } from "@/components/ui/button";
import LocalePicker from "@/components/LocalePicker/LocalePicker";
import NotificationBell from "@/components/NotificationBell/NotificationBell";

function NavAvatar({ user }) {
  const { userInfoCopy } = useLocalizedCopy();
  return (
    <span className="flex h-7 w-7 items-center justify-center overflow-hidden rounded-full bg-secondary">
      {user?.avatar_url ? (
        // eslint-disable-next-line @next/next/no-img-element -- same-origin /media URL; next/image optimizer adds config for no benefit at 28px
        <img
          src={user.avatar_url}
          alt={userInfoCopy.avatarAlt(user?.username)}
          className="h-full w-full object-cover"
        />
      ) : (
        <User size={15} className="text-muted-foreground" />
      )}
    </span>
  );
}

export default function NavBar() {
  const { navCopy, siteCopy } = useLocalizedCopy();
  const navItems = navCopy.items;
  const [mobileOpen, setMobileOpen] = useState(false);
  const { isAuthenticated, logout, user } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  const handleLogout = () => {
    logout();
    router.push("/");
  };

  return (
    <header className="sticky top-0 z-50 border-b border-border bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80">
      <div className="container flex h-16 items-center justify-between">
        <Link href="/" className="flex items-center gap-3 leading-none">
          <Image
            src="/images/vezilka-logo-v2.png"
            alt={siteCopy.logoAlt}
            width={40}
            height={40}
            priority
            className="block h-10 w-10 shrink-0 object-contain [transform:translateY(0px)]"
          />
          <span className="font-display text-xl font-bold text-foreground leading-none">
            {siteCopy.name}
          </span>
        </Link>

        <nav className="hidden items-center gap-1 md:flex">
          {navItems.map((item) => (
            <Link
              key={item.path}
              href={item.path}
              className={`rounded-md px-3 py-2 text-sm font-medium transition-colors hover:bg-secondary ${
                pathname === item.path
                  ? "text-primary font-semibold"
                  : "text-muted-foreground"
              }`}
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="hidden items-center gap-3 md:flex">
          <LocalePicker />
          {isAuthenticated ? (
            <>
              <NotificationBell />
              <Link href="/profile">
                <Button variant="ghost" size="sm" className="gap-2" title={navCopy.profile}>
                  <NavAvatar user={user} />
                  {user?.first_name || navCopy.profile}
                </Button>
              </Link>
              <Button
                variant="ghost"
                size="sm"
                onClick={handleLogout}
                aria-label={navCopy.logout}
                title={navCopy.logout}
              >
                <LogOut size={16} />
              </Button>
            </>
          ) : (
            <>
              <Link href="/login">
                <Button variant="ghost" size="sm">{navCopy.login}</Button>
              </Link>
              <Link href="/register">
                <Button variant="default" size="sm">{navCopy.register}</Button>
              </Link>
            </>
          )}
        </div>

        <button
          className="p-2 text-foreground md:hidden"
          onClick={() => setMobileOpen(!mobileOpen)}
          aria-label={mobileOpen ? navCopy.closeMenu : navCopy.openMenu}
        >
          {mobileOpen ? <X size={24} /> : <Menu size={24} />}
        </button>
      </div>

      {mobileOpen && (
        <div className="border-t border-border bg-background p-4 md:hidden">
          <nav className="flex flex-col gap-2">
            {navItems.map((item) => (
              <Link
                key={item.path}
                href={item.path}
                onClick={() => setMobileOpen(false)}
                className={`rounded-md px-3 py-2 text-sm font-medium transition-colors hover:bg-secondary ${
                  pathname === item.path ? "text-primary font-semibold" : "text-muted-foreground"
                }`}
              >
                {item.label}
              </Link>
            ))}
            <div className="mt-3 flex flex-col gap-2 border-t border-border pt-3">
              <LocalePicker mobile />
              {isAuthenticated ? (
                <>
                  <div className="flex items-center gap-2 px-1">
                    <NotificationBell />
                  </div>
                  <Link href="/profile" onClick={() => setMobileOpen(false)}>
                    <Button variant="ghost" className="w-full gap-2">
                      <NavAvatar user={user} />
                      {user?.first_name || navCopy.profile}
                    </Button>
                  </Link>
                  <Button variant="ghost" className="w-full" onClick={() => { handleLogout(); setMobileOpen(false); }}>
                    {navCopy.logout}
                  </Button>
                </>
              ) : (
                <>
                  <Link href="/login" onClick={() => setMobileOpen(false)}>
                    <Button variant="ghost" className="w-full">{navCopy.login}</Button>
                  </Link>
                  <Link href="/register" onClick={() => setMobileOpen(false)}>
                    <Button variant="default" className="w-full">{navCopy.register}</Button>
                  </Link>
                </>
              )}
            </div>
          </nav>
        </div>
      )}
    </header>
  );
}
