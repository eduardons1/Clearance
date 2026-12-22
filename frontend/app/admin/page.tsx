"use client";

import { FormEvent, Fragment, useCallback, useEffect, useState } from "react";
import { api, type AdminGroup, type AdminUser } from "@/lib/api";
import styles from "./admin.module.css";

const EVERYONE = "all-employees";

function AccessFields({
  groups,
  chosen,
  onChosen,
  mayUpload,
  onMayUpload,
}: {
  groups: AdminGroup[];
  chosen: string[];
  onChosen: (groups: string[]) => void;
  mayUpload: boolean;
  onMayUpload: (value: boolean) => void;
}) {
  return (
    <>
      <fieldset className={styles.groups}>
        <legend>Groups</legend>
        {groups.map((group) => (
          <label key={group.key} className="check">
            <input
              type="checkbox"
              // the server adds everyone to this group, so it cannot be cleared
              disabled={group.key === EVERYONE}
              checked={group.key === EVERYONE || chosen.includes(group.key)}
              onChange={(event) =>
                onChosen(
                  event.target.checked
                    ? [...chosen, group.key]
                    : chosen.filter((key) => key !== group.key),
                )
              }
            />
            {group.name}
          </label>
        ))}
      </fieldset>
      <label className="check">
        <input
          type="checkbox"
          checked={mayUpload}
          onChange={(event) => onMayUpload(event.target.checked)}
        />
        May upload documents
      </label>
    </>
  );
}

function EditAccess({
  user,
  groups,
  onSave,
  onCancel,
}: {
  user: AdminUser;
  groups: AdminGroup[];
  onSave: (groups: string[], mayUpload: boolean) => Promise<void>;
  onCancel: () => void;
}) {
  const [chosen, setChosen] = useState(user.groups);
  const [mayUpload, setMayUpload] = useState(user.may_upload);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    await onSave(chosen, mayUpload);
    setBusy(false);
  }

  return (
    <form className={styles.form} aria-label={`Access for ${user.username}`} onSubmit={submit}>
      <AccessFields
        groups={groups}
        chosen={chosen}
        onChosen={setChosen}
        mayUpload={mayUpload}
        onMayUpload={setMayUpload}
      />
      <div className={styles.formActions}>
        <button type="submit" className="button primary" disabled={busy}>
          Save access
        </button>
        <button type="button" className="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

export default function AdminPage() {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [groups, setGroups] = useState<AdminGroup[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [secret, setSecret] = useState<{ username: string; key: string } | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [username, setUsername] = useState("");
  const [role, setRole] = useState("employee");
  const [mayUpload, setMayUpload] = useState(false);
  const [chosen, setChosen] = useState<string[]>([]);
  const [groupKey, setGroupKey] = useState("");
  const [groupName, setGroupName] = useState("");

  const load = useCallback(
    () =>
      Promise.all([api.adminUsers(), api.adminGroups()]).then(([nextUsers, nextGroups]) => {
        setUsers(nextUsers);
        setGroups(nextGroups);
      }),
    [],
  );

  useEffect(() => {
    load().catch((err: Error) => setError(err.message));
  }, [load]);

  // every change goes through here, so none can fail without a message
  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  function invite(event: FormEvent) {
    event.preventDefault();
    return run(async () => {
      const created = await api.invite({ username, role, may_upload: mayUpload, groups: chosen });
      setSecret({ username: created.username, key: created.key });
      // back to the least access, so the next invite does not inherit this one's
      setUsername("");
      setRole("employee");
      setMayUpload(false);
      setChosen([]);
    });
  }

  function createGroup(event: FormEvent) {
    event.preventDefault();
    return run(async () => {
      await api.createGroup(groupKey, groupName);
      setGroupKey("");
      setGroupName("");
    });
  }

  function newKey(user: AdminUser) {
    const warning = `Create a new key for ${user.username}? The current password stops working.`;
    if (!user.pending && !window.confirm(warning)) return;
    return run(async () => {
      const { key } = await api.resetKey(user.id);
      setSecret({ username: user.username, key });
    });
  }

  function deactivate(user: AdminUser) {
    if (!window.confirm(`Deactivate ${user.username}? They are signed out at once.`)) return;
    return run(() => api.deactivate(user.id));
  }

  const nameOf = (key: string) => groups.find((group) => group.key === key)?.name ?? key;

  return (
    <main className={styles.page}>
      <div className={styles.inner}>
        <header>
          <h1>Admin</h1>
          <p className={styles.muted}>People, what they may read, and who may upload.</p>
        </header>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {secret && (
          <div className={styles.secret} role="status">
            Key for {secret.username}
            <code>{secret.key}</code>
            <span className={styles.muted}>
              Shown only once. It works once, at /activate, within 48 hours.
            </span>
          </div>
        )}

        <section className={styles.section}>
          <h2>People</h2>
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Username</th>
                  <th>Role</th>
                  <th>Groups</th>
                  <th>May upload</th>
                  <th>State</th>
                  <th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {users.map((user) => (
                  <Fragment key={user.id}>
                    <tr className={editing === user.id ? styles.editing : undefined}>
                      <td>{user.username}</td>
                      <td>{user.role === "director" ? "Director" : "Employee"}</td>
                      <td>{user.groups.map(nameOf).join(", ")}</td>
                      <td>{user.may_upload ? "Yes" : "No"}</td>
                      <td>{!user.active ? "Inactive" : user.pending ? "Pending" : "Active"}</td>
                      <td>
                        <div className={styles.rowActions}>
                          <button
                            type="button"
                            className="button"
                            aria-label={`Edit access for ${user.username}`}
                            aria-expanded={editing === user.id}
                            onClick={() => setEditing(editing === user.id ? null : user.id)}
                          >
                            Edit
                          </button>
                          <button type="button" className="button" onClick={() => newKey(user)}>
                            New key
                          </button>
                          {user.pending && (
                            <button
                              type="button"
                              className="button"
                              onClick={() => run(() => api.cancelInvite(user.id))}
                            >
                              Cancel invite
                            </button>
                          )}
                          {user.active ? (
                            <button
                              type="button"
                              className="button"
                              onClick={() => deactivate(user)}
                            >
                              Deactivate
                            </button>
                          ) : (
                            <button
                              type="button"
                              className="button"
                              onClick={() => run(() => api.activateUser(user.id))}
                            >
                              Activate
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                    {editing === user.id && (
                      <tr>
                        <td colSpan={6}>
                          <EditAccess
                            user={user}
                            groups={groups}
                            onCancel={() => setEditing(null)}
                            onSave={(nextGroups, nextMayUpload) =>
                              run(async () => {
                                await api.setAccess(user.id, nextGroups, nextMayUpload);
                                setEditing(null);
                              })
                            }
                          />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className={styles.section}>
          <h2>Invite someone</h2>
          <form className={styles.form} aria-label="Invite" onSubmit={invite}>
            <div className={styles.pair}>
              <label className="field">
                Username
                <input
                  className="input"
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  autoComplete="off"
                  required
                />
              </label>
              <label className="field">
                Role
                <select
                  className="input"
                  value={role}
                  onChange={(event) => setRole(event.target.value)}
                >
                  <option value="employee">Employee</option>
                  <option value="director">Director</option>
                </select>
              </label>
            </div>
            <AccessFields
              groups={groups}
              chosen={chosen}
              onChosen={setChosen}
              mayUpload={mayUpload}
              onMayUpload={setMayUpload}
            />
            <div className={styles.formActions}>
              <button type="submit" className="button primary">
                Create invite
              </button>
            </div>
          </form>
        </section>

        <section className={styles.section}>
          <h2>Groups</h2>
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Key</th>
                  <th>People</th>
                </tr>
              </thead>
              <tbody>
                {groups.map((group) => (
                  <tr key={group.key}>
                    <td>{group.name}</td>
                    <td>{group.key}</td>
                    <td>{users.filter((user) => user.groups.includes(group.key)).length}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <form className={styles.form} aria-label="New group" onSubmit={createGroup}>
            <div className={styles.pair}>
              <label className="field">
                Key
                <input
                  className="input"
                  value={groupKey}
                  onChange={(event) => setGroupKey(event.target.value)}
                  placeholder="sales-team"
                  autoComplete="off"
                  required
                />
              </label>
              <label className="field">
                Name
                <input
                  className="input"
                  value={groupName}
                  onChange={(event) => setGroupName(event.target.value)}
                  placeholder="Sales team"
                  autoComplete="off"
                  required
                />
              </label>
            </div>
            <div className={styles.formActions}>
              <button type="submit" className="button primary">
                Create group
              </button>
            </div>
          </form>
        </section>
      </div>
    </main>
  );
}
