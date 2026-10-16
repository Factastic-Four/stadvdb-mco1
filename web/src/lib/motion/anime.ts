import { animate, stagger } from 'animejs'
import type { Action } from 'svelte/action'

const MAX_ANIMATED_ROWS = 24

const prefersReducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

type RevealOptions = { index?: number; step?: number }

export const reveal: Action<HTMLElement, RevealOptions | undefined> = (node, options = {}) => {
  if (prefersReducedMotion()) return
  node.style.opacity = '0'
  const animation = animate(node, {
    opacity: [0, 1],
    translateY: [12, 0],
    duration: 500,
    delay: (options.index ?? 0) * (options.step ?? 40),
    ease: 'outCubic',
  })
  return {
    destroy() {
      animation.revert()
    },
  }
}

export const growBar: Action<HTMLElement, number> = (node, share) => {
  let current = prefersReducedMotion() ? share : 0
  node.style.transform = `scaleX(${current})`
  let animation: ReturnType<typeof animate> | null = null
  const run = (target: number) => {
    animation?.pause()
    if (prefersReducedMotion()) {
      node.style.transform = `scaleX(${target})`
      current = target
      return
    }
    const state = { value: current }
    animation = animate(state, {
      value: target,
      duration: 700,
      ease: 'outExpo',
      onUpdate: () => {
        current = state.value
        node.style.transform = `scaleX(${current})`
      },
    })
  }
  run(share)
  return {
    update: run,
    destroy() {
      animation?.pause()
    },
  }
}

export const staggerRows: Action<HTMLElement, string> = (node, key) => {
  let animation: ReturnType<typeof animate> | null = null
  let frame = 0
  const run = () => {
    if (prefersReducedMotion()) return
    cancelAnimationFrame(frame)
    frame = requestAnimationFrame(() => {
      animation?.revert()
      const rows = [...node.querySelectorAll('tr')].slice(0, MAX_ANIMATED_ROWS)
      if (rows.length === 0) return
      animation = animate(rows, {
        opacity: [0, 1],
        translateX: [-8, 0],
        delay: stagger(18),
        duration: 350,
        ease: 'outQuad',
      })
    })
  }
  run()
  void key
  return {
    update: run,
    destroy() {
      cancelAnimationFrame(frame)
      animation?.revert()
    },
  }
}

export function tween(from: number, to: number, onUpdate: (value: number) => void, duration = 700): () => void {
  if (prefersReducedMotion()) {
    onUpdate(to)
    return () => {}
  }
  const state = { value: from }
  const animation = animate(state, {
    value: to,
    duration,
    ease: 'outExpo',
    onUpdate: () => onUpdate(state.value),
  })
  return () => {
    animation.pause()
  }
}
