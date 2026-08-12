'use client';

import { useState } from "react";
import GroupsHub from "./GroupsHub";
import GroupView from "./GroupView";

// The „Групи" profile category: a hub (your groups + create); selecting a group
// swaps the pane to its view, with an in-pane back button. No routes.
export default function GroupsArea() {
  const [selectedId, setSelectedId] = useState(null);

  return selectedId ? (
    <GroupView groupId={selectedId} onBack={() => setSelectedId(null)} />
  ) : (
    <GroupsHub onSelect={setSelectedId} />
  );
}
