"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

import { api, DEMO_USER_KEY, demoUser, type DemoUser } from "@/lib/api";

const noSubscription = () => () => {};

// shortcut(M2): a picker stands in for sign-in; M2 replaces it with OIDC
export default function DemoSwitcher() {
  const [users, setUsers] = useState<DemoUser[]>([]);
  // localStorage exists only in the browser: the server renders "", the browser the choice.
  // No subscription: the choice changes only through switchTo, which reloads the page.
  const current = useSyncExternalStore(noSubscription, demoUser, () => "");

  useEffect(() => {
    api.demoUsers().then(setUsers, () => setUsers([]));
  }, []);

  function switchTo(id: string) {
    localStorage.setItem(DEMO_USER_KEY, id);
    // a reload drops the open conversation and every list fetched as the previous user
    window.location.reload();
  }

  return (
    <div className="demo">
      <span className="badge">Demo mode</span>
      <label>
        Signed in as{" "}
        <select value={current} onChange={(e) => switchTo(e.target.value)}>
          {users.map((user) => (
            <option key={user.id} value={user.id}>
              {user.name}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
