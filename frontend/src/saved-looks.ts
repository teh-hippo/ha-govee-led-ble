import type { ReactiveController, ReactiveControllerHost } from "lit";
import type { EffectStudioApi } from "./api";
import type { LibraryItem, LibrarySummary } from "./types";

interface Wanted {
  api: EffectStudioApi;
  items: LibrarySummary[];
  /** Looks the open effect uses, which its bulbs need before any others are listed. */
  linked: Set<string>;
  /** Whether the list of saved looks is on screen. */
  listed: boolean;
}

const CONCURRENT = 4;

/** Loads the content of saved looks a few at a time.  A look that fails is asked for again only when it changes or on `retry`. */
export class SavedLooks implements ReactiveController {
  public readonly originals = new Map<string, LibraryItem>();
  private readonly loading = new Set<string>();
  private readonly failures = new Map<string, number>();

  public constructor(private readonly host: ReactiveControllerHost, private readonly wanted: () => Wanted | undefined) {
    host.addController(this);
  }

  public hostUpdated() {
    const wanted = this.wanted();
    if (!wanted) return;
    const { api, items, linked, listed } = wanted;
    const missing = items.filter(({ id, version }) => (listed || linked.has(id)) && !this.loading.has(id)
      && this.originals.get(id)?.version !== version && this.failures.get(id) !== version);
    missing.sort((a, b) => Number(linked.has(b.id)) - Number(linked.has(a.id)));
    for (const summary of missing.slice(0, CONCURRENT - this.loading.size)) void this.load(api, summary);
  }

  public failed(items: LibrarySummary[]) {
    return items.some(({ id, version }) => this.failures.get(id) === version);
  }

  public retry() {
    this.failures.clear();
    this.host.requestUpdate();
  }

  private async load(api: EffectStudioApi, { id, version }: LibrarySummary) {
    this.loading.add(id);
    try {
      this.originals.set(id, await api.item(id));
      this.failures.delete(id);
    } catch {
      this.failures.set(id, version);
    } finally {
      this.loading.delete(id);
      this.host.requestUpdate();
    }
  }
}
