'use client';

import { useLocalizedCopy } from "@/i18n/useLocalizedCopy";

import { useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import Dropdown from "@/components/ui/dropdown";
import setMunicipality from "@/lib/setMunicipality";
import { getMunicipalityOptions } from "@/lib/municipalities";

// Editable Општина control: a dropdown seeded from the saved value + a Save
// button enabled once the selection changes. Saves via the dedicated endpoint
// and syncs AuthContext.
export default function MunicipalityField() {
  const { errorCopy, personalDataCopy, errorMessage, municipalityCopy } = useLocalizedCopy();
  const municipalityOptions = getMunicipalityOptions(municipalityCopy);
  const { user, updateUser } = useAuth();
  const saved = user?.municipality ?? "";
  const [value, setValue] = useState(saved);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(false);
  const [saving, setSaving] = useState(false);

  // Reseed if the saved value changes externally (e.g. after refreshUser).
  const [seen, setSeen] = useState(saved);
  if (saved !== seen) {
    setSeen(saved);
    setValue(saved);
  }

  const dirty = value !== saved && value !== "";

  const handleSave = async () => {
    setError(null);
    setSuccess(false);
    setSaving(true);
    try {
      await setMunicipality({ municipality: value });
      updateUser({ municipality: value });
      setSuccess(true);
      setTimeout(() => setSuccess(false), 2000);
    } catch (err) {
      setError(errorMessage(err, errorCopy.profile.setMunicipalityFailed));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-1.5 sm:col-span-2">
      <label className="text-xs font-medium text-muted-foreground">
        {personalDataCopy.fields.municipality}
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1">
          <Dropdown
            value={value}
            onChange={setValue}
            options={municipalityOptions}
            placeholder={personalDataCopy.municipalityPlaceholder}
            menuClassName="max-h-60"
          />
        </div>
        <Button variant="default" size="sm" onClick={handleSave} disabled={!dirty || saving}>
          {personalDataCopy.municipalitySave}
        </Button>
      </div>
      {error && <p className="text-xs text-destructive">{error}</p>}
      {success && <p className="text-xs text-green-700">{personalDataCopy.municipalitySaved}</p>}
    </div>
  );
}
