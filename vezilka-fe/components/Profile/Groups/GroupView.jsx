'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import GroupInfo from "./GroupInfo";
import GroupDonationsView from "./GroupDonationsView";
import { getGroup } from "@/lib/groups";

const TABS = ["info", "donations"];

export default function GroupView({ groupId, onBack }) {
  const { groupsCopy, errorCopy, errorMessage } = useLocalizedCopy();
  const [group, setGroup] = useState(null);
  const [tab, setTab] = useState("info");
  const [error, setError] = useState(null);

  const load = async () => {
    try {
      setGroup(await getGroup(groupId));
    } catch (e) {
      if (e.status === 404) {
        onBack();
        return;
      }
      setError(errorMessage(e, errorCopy.groups.loadFailed));
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [groupId]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button variant="ghost" size="sm" onClick={onBack} className="gap-1.5">
          <ArrowLeft size={16} /> {groupsCopy.back}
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
              {groupsCopy.tabs[t]}
            </button>
          ))}
        </div>
      </div>

      {error && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}

      {!group ? null : tab === "info" ? (
        <GroupInfo group={group} onChanged={load} onDeleted={onBack} />
      ) : (
        <GroupDonationsView groupId={groupId} members={group.members} />
      )}
    </div>
  );
}
