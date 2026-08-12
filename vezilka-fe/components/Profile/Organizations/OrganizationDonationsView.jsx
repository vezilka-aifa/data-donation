'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useState } from "react";
import Dropdown from "@/components/ui/dropdown";
import Pagination from "@/components/ui/pagination";
import SubmissionItem from "../Submissions/SubmissionItem";
import { getOrganizationDonations } from "@/lib/organizations";

import { isFeatureKeyHidden } from "@/lib/featureFlags";

// Modality options in the order they appear in the dropdown. Keys are the BE
// submission `_type` values; labels come from the copy module. Hidden-feature
// modalities (ocr / scanned_checks this release) are filtered out.
const MODALITY_KEYS = ["audio", "handwritten", "ocr", "scanned_checks", "raw_text"].filter(
  (key) => !isFeatureKeyHidden(key)
);
const PAGE_SIZE = 10;

export default function OrganizationDonationsView({ organizationId, members }) {
  const { errorCopy, organizationsCopy, errorMessage } = useLocalizedCopy();
  const [member, setMember] = useState("all");
  const [modality, setModality] = useState("all");
  const [page, setPage] = useState(1);
  const [donations, setDonations] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setDonations(null);
      setError(null);
      try {
        const res = await getOrganizationDonations(organizationId, { member, type: modality });
        if (!cancelled) setDonations(res.donations);
      } catch (e) {
        if (!cancelled) setError(errorMessage(e, errorCopy.organizations.loadFailed));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [organizationId, member, modality, errorCopy.organizations.loadFailed, errorMessage]);

  const memberOptions = [
    { value: "all", label: organizationsCopy.allMembers },
    ...(members || []).map((m) => ({ value: m.id, label: m.username })),
  ];
  const modalityOptions = [
    { value: "all", label: organizationsCopy.allModalities },
    ...MODALITY_KEYS.map((k) => ({ value: k, label: organizationsCopy.modalities[k] })),
  ];

  // Client-side pagination (10/page); `safePage` clamps if the list shrank.
  // The "all" modality returns every `_type` from the BE, so drop any
  // hidden-feature types (ocr / scanned_checks this release) on the FE too.
  const list = (donations ?? []).filter((d) => !isFeatureKeyHidden(d._type));
  const totalPages = Math.max(1, Math.ceil(list.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pageStart = (safePage - 1) * PAGE_SIZE;
  const pageItems = list.slice(pageStart, pageStart + PAGE_SIZE);

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-muted-foreground">{organizationsCopy.filterMember}</label>
          <Dropdown value={member} onChange={(v) => { setMember(v); setPage(1); }} options={memberOptions} />
        </div>
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-muted-foreground">{organizationsCopy.filterModality}</label>
          <Dropdown value={modality} onChange={(v) => { setModality(v); setPage(1); }} options={modalityOptions} />
        </div>
      </div>

      {error && <p className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}

      {donations === null ? null : donations.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted-foreground">{organizationsCopy.donationsEmpty}</p>
      ) : (
        <>
          <div className="space-y-2">
            {pageItems.map((d, index) => (
              <SubmissionItem
                key={`${d._type}-${d.id}`}
                entry={d}
                type={d._type}
                member={d.owner}
                readOnly
                displayIndex={pageStart + index + 1}
              />
            ))}
          </div>
          <Pagination page={safePage} totalPages={totalPages} onChange={setPage} />
        </>
      )}
    </div>
  );
}
