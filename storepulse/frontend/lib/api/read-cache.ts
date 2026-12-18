// Per-tab read cache. Never persist tokens or feedback in browser storage.
export class ReadCache {
  private user = "";
  private entries = new Map<
    string,
    { expires: number; value: Promise<unknown> }
  >();

  reset() {
    this.user = "";
    this.entries.clear();
  }

  read<T>(user: string, path: string, load: () => Promise<T>): Promise<T> {
    if (user !== this.user) {
      this.reset();
      this.user = user;
    }
    const hit = this.entries.get(path);
    if (hit && hit.expires > Date.now()) return hit.value as Promise<T>;
    if (this.entries.size >= 32)
      this.entries.delete(this.entries.keys().next().value!);
    const entry = { expires: Infinity, value: load() };
    this.entries.set(path, entry);
    entry.value.then(
      () => {
        entry.expires =
          Date.now() +
          (path.endsWith("/stores") ||
          path.endsWith("/taxonomy") ||
          path.endsWith("/weeks")
            ? 300000
            : 30000);
      },
      () => {
        if (this.entries.get(path) === entry) this.entries.delete(path);
      },
    );
    return entry.value;
  }
}

export const dashboardCache = new ReadCache();
