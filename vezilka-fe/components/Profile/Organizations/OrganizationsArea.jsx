'use client';

import { useState } from "react";
import OrganizationsHub from "./OrganizationsHub";
import OrganizationView from "./OrganizationView";

// The „Организации" profile category: a hub (your organizations + create);
// selecting one swaps the pane to its view, with an in-pane back button. No
// routes.
export default function OrganizationsArea() {
  const [selectedId, setSelectedId] = useState(null);

  return selectedId ? (
    <OrganizationView organizationId={selectedId} onBack={() => setSelectedId(null)} />
  ) : (
    <OrganizationsHub onSelect={setSelectedId} />
  );
}
