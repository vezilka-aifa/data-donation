"use client";

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Image from "next/image";
import { ArrowRight } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import Dropdown from "@/components/ui/dropdown";
import SearchableCombobox from "@/components/ui/searchable-combobox";
import GroupAvatar from "@/components/Profile/Groups/GroupAvatar";
import setEmail from "@/lib/setEmail";
import setMunicipality from "@/lib/setMunicipality";
import { finishOnboarding } from "@/lib/finishOnboarding";
import { searchGroups, joinGroup, createGroup } from "@/lib/groups";
import { searchOrganizations, joinOrganization, createOrganization } from "@/lib/organizations";
import { getMunicipalityOptions } from "@/lib/municipalities";

/**
 * Post-signup onboarding shown once (gated on onboarding_completed_at) to every
 * new user. All fields optional. Email section only appears when the account
 * has no email (folds in the old OAuth email-setup). Group/org selections JOIN
 * immediately; Finish/Skip just stamp the completion flag.
 */
export default function OnboardingForm() {
  const { authSharedCopy, errorCopy, onboardingCopy, errorMessage, municipalityCopy } = useLocalizedCopy();
  const municipalityOptions = getMunicipalityOptions(municipalityCopy);
  const router = useRouter();
  const { user, accessToken, refreshUser } = useAuth();

  const needsEmail = user?.has_email === false;
  const [emailValue, setEmailValue] = useState("");
  const [municipality, setMunicipalityValue] = useState(user?.municipality ?? "");
  const [joinedGroups, setJoinedGroups] = useState([]);
  const [joinedOrgs, setJoinedOrgs] = useState([]);
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const addUnique = (list, item) =>
    list.some((x) => x.id === item.id) ? list : [...list, item];

  const handleJoinGroup = async (row) => {
    setError(null);
    try {
      await joinGroup(row.id);
      setJoinedGroups((cur) => addUnique(cur, row));
    } catch (e) {
      setError(errorMessage(e, errorCopy.groups.joinFailed));
    }
  };

  const handleCreateGroup = async (name) => {
    setError(null);
    try {
      const g = await createGroup(name);
      setJoinedGroups((cur) => addUnique(cur, g));
    } catch (e) {
      setError(errorMessage(e, errorCopy.groups.createFailed));
    }
  };

  const handleJoinOrg = async (row) => {
    setError(null);
    try {
      await joinOrganization(row.id);
      setJoinedOrgs((cur) => addUnique(cur, row));
    } catch (e) {
      setError(errorMessage(e, errorCopy.organizations.joinFailed));
    }
  };

  const handleCreateOrg = async (name) => {
    setError(null);
    try {
      const o = await createOrganization(name);
      setJoinedOrgs((cur) => addUnique(cur, o));
    } catch (e) {
      setError(errorMessage(e, errorCopy.organizations.createFailed));
    }
  };

  const complete = () => router.replace("/");

  const handleFinish = async () => {
    if (submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const trimmedEmail = emailValue.trim();
      if (needsEmail && trimmedEmail) {
        await setEmail({ email: trimmedEmail, accessToken });
      }
      if (municipality && municipality !== (user?.municipality ?? "")) {
        await setMunicipality({ municipality });
      }
      await finishOnboarding();
      await refreshUser();
      complete();
    } catch (e) {
      setError(errorMessage(e, errorCopy.auth.setEmailFailed));
      setSubmitting(false);
    }
  };

  const handleSkip = async () => {
    if (submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await finishOnboarding();
      await refreshUser();
      complete();
    } catch (e) {
      setError(errorMessage(e, errorCopy.auth.skipFailed));
      setSubmitting(false);
    }
  };

  const renderRow = (row) => (
    <span className="flex min-w-0 items-center gap-2">
      <GroupAvatar url={row.avatar_url} name={row.name} size={28} />
      <span className="min-w-0 truncate">{row.name}</span>
      {typeof row.member_count === "number" && (
        <span className="shrink-0 text-xs text-muted-foreground">
          {onboardingCopy.membersCount(row.member_count)}
        </span>
      )}
    </span>
  );

  const chips = (items) => (
    <div className="mt-2 flex flex-wrap gap-2">
      {items.map((it) => (
        <span
          key={it.id}
          className="inline-flex items-center gap-1.5 rounded-full bg-secondary px-3 py-1 text-xs font-medium text-foreground"
        >
          <GroupAvatar url={it.avatar_url} name={it.name} size={20} />
          {it.name}
        </span>
      ))}
    </div>
  );

  return (
    <section className="py-16">
      <div className="container flex justify-center">
        <div className="w-full max-w-lg">
          {error && (
            <div className="mb-4 rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
              {error}
            </div>
          )}

          <div className="mb-8 text-center">
            <Image
              src="/images/vezilka-logo-v2.png"
              alt={authSharedCopy.logoAlt}
              width={64}
              height={64}
              className="mx-auto mb-4"
            />
            <h1 className="font-display text-2xl font-bold text-foreground">{onboardingCopy.title}</h1>
            <p className="mt-2 text-sm text-muted-foreground">{onboardingCopy.intro}</p>
          </div>

          <div className="card-heritage-static space-y-6">
            {needsEmail && (
              <div>
                <label htmlFor="onboarding-email" className="mb-1.5 block text-sm font-medium text-foreground">
                  {onboardingCopy.emailHeading}
                </label>
                <input
                  id="onboarding-email"
                  type="email"
                  value={emailValue}
                  onChange={(e) => setEmailValue(e.target.value)}
                  placeholder={authSharedCopy.emailPlaceholder}
                  autoComplete="email"
                  className="w-full rounded-lg border border-input bg-background px-4 py-2.5 text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                />
                <p className="mt-1.5 text-xs text-muted-foreground">{onboardingCopy.emailNote}</p>
              </div>
            )}

            <div>
              <label className="mb-1.5 block text-sm font-medium text-foreground">
                {onboardingCopy.municipalityHeading}
              </label>
              <Dropdown
                value={municipality}
                onChange={setMunicipalityValue}
                options={municipalityOptions}
                placeholder={onboardingCopy.municipalityPlaceholder}
                menuClassName="max-h-60"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-sm font-medium text-foreground">
                {onboardingCopy.groupsHeading}
              </label>
              <SearchableCombobox
                fetcher={searchGroups}
                onSelectExisting={handleJoinGroup}
                onCreate={handleCreateGroup}
                createLabel={onboardingCopy.createOption}
                placeholder={onboardingCopy.searchPlaceholder}
                renderRow={renderRow}
              />
              {joinedGroups.length > 0 && chips(joinedGroups)}
            </div>

            <div>
              <label className="mb-1.5 block text-sm font-medium text-foreground">
                {onboardingCopy.organizationsHeading}
              </label>
              <SearchableCombobox
                fetcher={searchOrganizations}
                onSelectExisting={handleJoinOrg}
                onCreate={handleCreateOrg}
                createLabel={onboardingCopy.createOption}
                placeholder={onboardingCopy.searchPlaceholder}
                renderRow={renderRow}
              />
              {joinedOrgs.length > 0 && chips(joinedOrgs)}
            </div>

            <div className="flex flex-col gap-2 border-t border-border pt-4 sm:flex-row sm:justify-end">
              <Button
                variant="outline"
                type="button"
                onClick={handleSkip}
                disabled={submitting}
                className="gap-2"
              >
                {onboardingCopy.skip} <ArrowRight size={14} />
              </Button>
              <Button
                variant="default"
                type="button"
                onClick={handleFinish}
                disabled={submitting}
              >
                {submitting ? onboardingCopy.saving : onboardingCopy.finish}
              </Button>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
