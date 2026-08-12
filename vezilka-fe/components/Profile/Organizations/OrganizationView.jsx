'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import OrganizationInfo from "./OrganizationInfo";
import OrganizationDonationsView from "./OrganizationDonationsView";
import { getOrganization } from "@/lib/organizations";

const TABS = ["info", "donations"];

export default function OrganizationView({ organizationId, onBack }) {
  const { organizationsCopy, errorCopy, errorMessage } = useLocalizedCopy();
  const [organization, setOrganization] = useState(null);
  const [tab, setTab] = useState("info");
  const [error, setError] = useState(null);

  const load = async () => {
    try {
      setOrganization(await getOrganization(organizationId));
    } catch (e) {
      if (e.status === 404) {
        onBack();
        return;
      }
      setError(errorMessage(e, errorCopy.organizations.loadFailed));
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [organizationId]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button variant="ghost" size="sm" onClick={onBack} className="gap-1.5">
          <ArrowLeft size={16} /> {organizationsCopy.back}
        </Button>
        <div className="flex gap-2">
          {TABS.map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTab(t)}
              className={`rounded-lg px-4 py-2 text-sm font-medium transition-colors ${
                tab === t
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:bg-secondary hover:text-foreground"
              }`}
            >
              {organizationsCopy.tabs[t]}
            </button>
          ))}
        </div>
      </div>

      {error && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}

      {!organization ? null : tab === "info" ? (
        <OrganizationInfo organization={organization} onChanged={load} onDeleted={onBack} />
      ) : (
        <OrganizationDonationsView organizationId={organizationId} members={organization.members} />
      )}
    </div>
  );
}
