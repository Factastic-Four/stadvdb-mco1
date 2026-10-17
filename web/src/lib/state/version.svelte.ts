import type { QueryVersion } from '$lib/reports/versions'

class VersionState {
  selected = $state<QueryVersion | null>(null)

  select(version: QueryVersion) {
    this.selected = version
  }
}

export const queryVersion = new VersionState()
