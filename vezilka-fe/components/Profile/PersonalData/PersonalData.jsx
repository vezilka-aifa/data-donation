'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useEffect, useState } from "react";
import { User } from "lucide-react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import AvatarUploadDialog from "../AvatarUploadDialog/AvatarUploadDialog";
import ConnectedAccountsPanel from "./ConnectedAccountsPanel";
import ChangeUsernameForm from "./ChangeUsernameForm";
import SetPasswordForm from "./SetPasswordForm";
import ChangePasswordForm from "./ChangePasswordForm";
import ReadonlyField from "./ReadonlyField";
import MunicipalityField from "./MunicipalityField";
import ModalityPointsGrid from "../ModalityPointsGrid";
import ContributionHeatmap from "@/components/ContributionHeatmap/ContributionHeatmap";
import { getMyContributions } from "@/lib/contributions";

export default function PersonalData() {
  const { personalDataCopy, userInfoCopy } = useLocalizedCopy();
  const { user, accessToken } = useAuth();
  const router = useRouter();
  const [showAvatar, setShowAvatar] = useState(false);
  const [editing, setEditing] = useState(null); // 'username' | 'password' | null
  const [contributions, setContributions] = useState(null);

  useEffect(() => {
    if (!accessToken) return;
    let active = true;
    getMyContributions()
      .then((data) => active && setContributions(data))
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [accessToken]);

  const hasEmail = Boolean(user?.has_email);
  const hasPassword = Boolean(user?.has_usable_password);
  const points = personalDataCopy.points;
  const modalityPoints = {
    audio: user?.audio_points,
    handwritten: user?.handwritten_points,
    ocr: user?.ocr_points,
    scanned_text: user?.scanned_text_points,
    raw_text: user?.raw_text_points,
    review: user?.review_points,
  };

  const toggle = (key) => setEditing((cur) => (cur === key ? null : key));

  return (
    <div className="space-y-6">
      {showAvatar && (
        <AvatarUploadDialog
          onClose={() => setShowAvatar(false)}
          currentAvatarUrl={user?.avatar_url}
        />
      )}

      {/* Section 1 - profile picture + connected accounts */}
      <section className="card-heritage-static space-y-5">
        <div className="flex items-center gap-4">
          <div className="flex h-20 w-20 shrink-0 items-center justify-center overflow-hidden rounded-full bg-secondary">
            {user?.avatar_url ? (
              // eslint-disable-next-line @next/next/no-img-element -- runtime same-origin /media URL
              <img
                src={user.avatar_url}
                alt={userInfoCopy.avatarAlt(user?.username)}
                className="h-full w-full object-cover"
              />
            ) : (
              <User className="text-muted-foreground" size={36} />
            )}
          </div>
          <div className="min-w-0">
            <h2 className="font-display text-base font-bold text-foreground">
              {personalDataCopy.pictureHeading}
            </h2>
            <Button variant="outline" size="sm" className="mt-2" onClick={() => setShowAvatar(true)}>
              {personalDataCopy.changeAvatar}
            </Button>
          </div>
        </div>

        <div className="border-t border-border pt-5">
          <h3 className="mb-3 font-display text-sm font-semibold text-foreground">
            {personalDataCopy.connectedHeading}
          </h3>
          <ConnectedAccountsPanel />
        </div>
      </section>

      {/* Section 2 - account */}
      <section className="card-heritage-static space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-display text-base font-bold text-foreground">
            {personalDataCopy.accountHeading}
          </h2>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={() => toggle("username")}>
              {userInfoCopy.changeUsername}
            </Button>
            {!hasEmail ? (
              <Button variant="outline" size="sm" onClick={() => router.push("/profile/add-email")}>
                {userInfoCopy.addEmail}
              </Button>
            ) : (
              <Button variant="outline" size="sm" onClick={() => toggle("password")}>
                {hasPassword ? userInfoCopy.changePassword : userInfoCopy.setPassword}
              </Button>
            )}
          </div>
        </div>

        {editing === "username" && <ChangeUsernameForm onClose={() => setEditing(null)} />}
        {editing === "password" && hasEmail && (
          hasPassword ? (
            <ChangePasswordForm onClose={() => setEditing(null)} />
          ) : (
            <SetPasswordForm onClose={() => setEditing(null)} />
          )
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <ReadonlyField label={personalDataCopy.fields.email} value={user?.email} />
          <ReadonlyField label={personalDataCopy.fields.username} value={user?.username} />
          <ReadonlyField label={personalDataCopy.fields.firstName} value={user?.first_name} />
          <ReadonlyField label={personalDataCopy.fields.lastName} value={user?.last_name} />
          <MunicipalityField />
        </div>
      </section>

      {/* Section 3 - points */}
      <section className="card-heritage-static space-y-3">
        <h2 className="font-display text-base font-bold text-foreground">
          {personalDataCopy.pointsHeading}
        </h2>
        <p className="text-sm text-muted-foreground">
          {points.total}:{" "}
          <span className="font-semibold tabular-nums text-foreground">
            {(user?.total_points ?? 0).toLocaleString()}
          </span>
        </p>
        {user?.pending_points > 0 && (
          <p className="text-xs text-muted-foreground">
            {points.pending}:{" "}
            <span className="font-semibold tabular-nums text-foreground">
              {user.pending_points.toLocaleString()}
            </span>
          </p>
        )}
        <ModalityPointsGrid points={modalityPoints} />
      </section>

      {/* Section 4 - activity heatmap */}
      {contributions && (
        <section className="card-heritage-static space-y-3">
          <h2 className="font-display text-base font-bold text-foreground">
            {personalDataCopy.heatmap.heading}
          </h2>
          <ContributionHeatmap data={contributions} />
        </section>
      )}
    </div>
  );
}
