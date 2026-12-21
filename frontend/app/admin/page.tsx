"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { api, type AdminGroup, type AdminUser } from "@/lib/api";
import styles from "./admin.module.css";

export default function AdminPage() {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [groups, setGroups] = useState<AdminGroup[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  const [username, setUsername] = useState("");
  const [role, setRole] = useState("employee");
  const [mayUpload, setMayUpload] = useState(false);
  const [chosen, setChosen] = useState<string[]>([]);
  const [groupKey, setGroupKey] = useState("");
  const [groupName, setGroupName] = useState("");

  const load = useCallback(() => {
    Promise.all([api.adminUsers(), api.adminGroups()])
      .then(([nextUsers, nextGroups]) => {
        setUsers(nextUsers);
        setGroups(nextGroups);
        setError(null);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function toggle(key: string, checked: boolean) {
    setChosen((current) => (checked ? [...current, key] : current.filter((item) => item !== key)));
  }

  async function invite(event: FormEvent) {
    event.preventDefault();
    try {
      const created = await api.invite({
        username,
        role,
        may_upload: mayUpload,
        groups: chosen,
      });
      setSecret(`Invite key for ${created.username}: ${created.key}`);
      setUsername("");
      setChosen([]);
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function createGroup(event: FormEvent) {
    event.preventDefault();
    try {
      await api.createGroup(groupKey, groupName);
      setGroupKey("");
      setGroupName("");
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function resetKey(user: AdminUser) {
    try {
      const result = await api.resetKey(user.id);
      setSecret(`New key for ${user.username}: ${result.key}`);
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <main className={styles.page}>
      <div className={styles.inner}>
        <h1>Admin</h1>
        {error && <p className={styles.error}>{error}</p>}
        {secret && <p className={styles.secret}>{secret}</p>}

        <section className={styles.section}>
          <h2>Invite</h2>
          <form className={styles.form} onSubmit={invite}>
            <label>
              Username
              <input value={username} onChange={(event) => setUsername(event.target.value)} required />
            </label>
            <label>
              Role
              <select value={role} onChange={(event) => setRole(event.target.value)}>
                <option value="employee">Employee</option>
                <option value="director">Director</option>
              </select>
            </label>
            <label className={styles.check}>
              <input
                type="checkbox"
                checked={mayUpload}
                onChange={(event) => setMayUpload(event.target.checked)}
              />
              May upload
            </label>
            <fieldset className={styles.groups}>
              <legend>Groups</legend>
              {groups.map((group) => (
                <label key={group.key} className={styles.check}>
                  <input
                    type="checkbox"
                    checked={chosen.includes(group.key)}
                    onChange={(event) => toggle(group.key, event.target.checked)}
                  />
                  {group.name}
                </label>
              ))}
            </fieldset>
            <button type="submit">Create invite</button>
          </form>
        </section>

        <section className={styles.section}>
          <h2>People</h2>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Username</th>
                <th>Role</th>
                <th>Groups</th>
                <th>State</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {users.map((user) => (
                <tr key={user.id}>
                  <td>{user.username}</td>
                  <td>{user.role}</td>
                  <td>{user.groups.join(", ")}</td>
                  <td>{user.pending ? "Pending" : user.active ? "Active" : "Inactive"}</td>
                  <td className={styles.rowActions}>
                    <button type="button" onClick={() => resetKey(user)}>
                      New key
                    </button>
                    {user.pending && (
                      <button type="button" onClick={() => api.cancelInvite(user.id).then(load)}>
                        Cancel invite
                      </button>
                    )}
                    {user.active ? (
                      <button
                        type="button"
                        onClick={() =>
                          api.deactivate(user.id).then(load, (err: Error) => setError(err.message))
                        }
                      >
                        Deactivate
                      </button>
                    ) : (
                      <button type="button" onClick={() => api.activateUser(user.id).then(load)}>
                        Activate
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <section className={styles.section}>
          <h2>Groups</h2>
          <form className={styles.form} onSubmit={createGroup}>
            <label>
              Key
              <input
                value={groupKey}
                onChange={(event) => setGroupKey(event.target.value)}
                placeholder="hr"
                required
              />
            </label>
            <label>
              Name
              <input
                value={groupName}
                onChange={(event) => setGroupName(event.target.value)}
                placeholder="HR"
                required
              />
            </label>
            <button type="submit">Create group</button>
          </form>
        </section>
      </div>
    </main>
  );
}
