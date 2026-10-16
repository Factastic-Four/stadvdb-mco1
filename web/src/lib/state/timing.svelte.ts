export type Timing = { milliseconds: number; finishedAt: number }

class TimingState {
  entries = $state<Record<string, Timing>>({})

  record(key: string, milliseconds: number) {
    this.entries[key] = { milliseconds, finishedAt: performance.now() }
  }
}

export const timing = new TimingState()

export const timingKey = (reportId: string, parameters: unknown) =>
  JSON.stringify([reportId, parameters])
