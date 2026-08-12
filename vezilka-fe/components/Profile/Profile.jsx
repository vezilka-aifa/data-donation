"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import { useAuth } from "@/context/AuthContext";
import ProfileNav from "./ProfileNav";
import PersonalData from "./PersonalData/PersonalData";
import GroupsArea from "./Groups/GroupsArea";
import OrganizationsArea from "./Organizations/OrganizationsArea";
import Submissions from "./Submissions/Submissions";

export default function ProfileCard() {
  const { profileCopy } = useLocalizedCopy();
  const { isAuthenticated, isLoading } = useAuth();
  const [category, setCategory] = useState("personal");

  // #151: proxy.js only checks for the *presence* of a refresh cookie - a
  // forged cookie passes the middleware (FE has no signing key). Gate render
  // on the AuthContext state so a forged-cookie visitor sees a loading state
  // (during silent refresh) then an explicit "not authenticated" message.
  if (isLoading) {
    return (
      <section className="py-10">
        <div className="container max-w-5xl">
          <div className="card-heritage-static py-10 text-center text-muted-foreground">
            {profileCopy.checkingSession}
          </div>
        </div>
      </section>
    );
  }
  if (!isAuthenticated) {
    return (
      <section className="py-10">
        <div className="container max-w-5xl">
          <div className="card-heritage-static py-10 text-center text-muted-foreground">
            {profileCopy.sessionExpired}
          </div>
        </div>
      </section>
    );
  }

  const navItems = [
    { key: "personal", label: profileCopy.nav.personal },
    { key: "organizations", label: profileCopy.nav.organizations },
    { key: "groups", label: profileCopy.nav.groups },
    { key: "donations", label: profileCopy.nav.donations },
  ];

  let content;
  if (category === "personal") {
    content = <PersonalData />;
  } else if (category === "donations") {
    content = (
      <div className="card-heritage-static">
        <Submissions />
      </div>
    );
  } else if (category === "groups") {
    content = <GroupsArea />;
  } else {
    content = <OrganizationsArea />;
  }

  return (
    <section className="py-10">
      <div className="container max-w-5xl lg:grid lg:grid-cols-[220px_1fr] lg:gap-6">
        <aside className="mb-4 lg:mb-0">
          <div className="lg:sticky lg:top-20">
            <ProfileNav items={navItems} active={category} onSelect={setCategory} />
          </div>
        </aside>
        <div className="min-w-0">{content}</div>
      </div>
    </section>
  );
}
