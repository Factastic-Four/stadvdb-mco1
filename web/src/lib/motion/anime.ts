import { animate, stagger } from 'animejs'
import type { Action } from 'svelte/action'

const MAX_ANIMATED_ROWS = 24

const prefersReducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

const randomBetween = (minimum: number, maximum: number) => minimum + Math.random() * (maximum - minimum)

type IdleOptions = { duration: number; ease?: string; alternate?: boolean; loopDelay?: number }

const idle =
  (
    properties: Record<string, number[] | string[]>,
    { duration, ease = 'inOutSine', alternate = true, loopDelay = 0 }: IdleOptions,
  ): Action<HTMLElement> =>
  (node) => {
    if (prefersReducedMotion()) return
    const animation = animate(node, {
      ...properties,
      duration,
      ease,
      alternate,
      loopDelay,
      loop: true,
      delay: randomBetween(0, duration),
    })
    return {
      destroy() {
        animation.revert()
      },
    }
  }

export const bob = idle({ translateY: [0, -5], rotate: [-4, 4] }, { duration: 2400 })

export const breathe = idle({ opacity: [0.3, 1], scale: [0.96, 1.06] }, { duration: 2800 })

export const glow = idle({ opacity: [0.55, 1] }, { duration: 1800 })

export const sheen = idle(
  { translateX: ['-130%', '260%'] },
  { duration: 1400, ease: 'inOutQuad', alternate: false, loopDelay: 5200 },
)

export const shift = idle({ backgroundPositionX: ['0%', '100%'] }, { duration: 5000 })

export const dance = idle({ translateY: [0, -6, 0] }, { duration: 700, ease: 'outQuad', alternate: false, loopDelay: 300 })

type PointerHandlers = {
  enter: (event: PointerEvent) => void
  move: (event: PointerEvent) => void
  leave: () => void
}

const pointerAction =
  (build: (node: HTMLElement) => PointerHandlers): Action<HTMLElement> =>
  (node) => {
    if (prefersReducedMotion()) return
    const handlers = build(node)
    node.addEventListener('pointerenter', handlers.enter)
    node.addEventListener('pointermove', handlers.move)
    node.addEventListener('pointerleave', handlers.leave)
    return {
      destroy() {
        node.removeEventListener('pointerenter', handlers.enter)
        node.removeEventListener('pointermove', handlers.move)
        node.removeEventListener('pointerleave', handlers.leave)
      },
    }
  }

export const spotlight = pointerAction((node) => {
  const state = { x: 0, y: 0, strength: 0 }
  const paint = () => {
    node.style.setProperty('--spot-x', `${state.x}px`)
    node.style.setProperty('--spot-y', `${state.y}px`)
    node.style.setProperty('--spot-strength', String(state.strength))
  }
  const local = (event: PointerEvent) => {
    const box = node.getBoundingClientRect()
    return { x: event.clientX - box.left, y: event.clientY - box.top }
  }
  const fade = (strength: number) => animate(state, { strength, duration: 400, ease: 'outQuad', onUpdate: paint })
  return {
    enter(event) {
      Object.assign(state, local(event))
      fade(1)
    },
    move(event) {
      animate(state, { ...local(event), duration: 280, ease: 'outQuad', onUpdate: paint })
    },
    leave: () => fade(0),
  }
})

const PARTICLE_COUNT = 32

export const particles: Action<HTMLElement> = (node) => {
  if (prefersReducedMotion()) return
  const dots = Array.from({ length: PARTICLE_COUNT }, () => {
    const dot = document.createElement('span')
    const size = randomBetween(2, 5)
    dot.className = 'particle'
    dot.style.left = `${randomBetween(0, 100)}%`
    dot.style.top = `${randomBetween(20, 100)}%`
    dot.style.width = dot.style.height = `${size}px`
    node.appendChild(dot)
    return dot
  })
  const animations = dots.map((dot) =>
    animate(dot, {
      translateY: [0, -randomBetween(80, 260)],
      translateX: [0, randomBetween(-70, 70)],
      opacity: [0, randomBetween(0.35, 0.8), 0],
      duration: randomBetween(9000, 18000),
      ease: 'inOutSine',
      loop: true,
      delay: randomBetween(0, 9000),
    }),
  )
  return {
    destroy() {
      animations.forEach((animation) => animation.revert())
      dots.forEach((dot) => dot.remove())
    },
  }
}

const GLOW_IDLE_MILLISECONDS = 2500
const GLOW_FOLLOW_MILLISECONDS = 900
const GLOW_WANDER_MILLISECONDS = 7000

export const cursorGlow: Action<HTMLElement> = (node) => {
  if (prefersReducedMotion()) return
  const state = { x: window.innerWidth / 2, y: window.innerHeight / 3 }
  let current: ReturnType<typeof animate> | null = null
  let idleTimer = 0
  const paint = () => {
    node.style.setProperty('--pointer-x', `${state.x}px`)
    node.style.setProperty('--pointer-y', `${state.y}px`)
  }
  const glideTo = (x: number, y: number, duration: number, onComplete: () => void = () => {}) => {
    current?.pause()
    current = animate(state, { x, y, duration, ease: 'inOutSine', onUpdate: paint, onComplete })
  }
  const wander = () =>
    glideTo(
      randomBetween(0.1, 0.9) * window.innerWidth,
      randomBetween(0.1, 0.9) * window.innerHeight,
      GLOW_WANDER_MILLISECONDS,
      wander,
    )
  const follow = (event: PointerEvent) => {
    window.clearTimeout(idleTimer)
    glideTo(event.clientX, event.clientY, GLOW_FOLLOW_MILLISECONDS)
    idleTimer = window.setTimeout(wander, GLOW_IDLE_MILLISECONDS)
  }
  paint()
  idleTimer = window.setTimeout(wander, GLOW_IDLE_MILLISECONDS)
  window.addEventListener('pointermove', follow)
  return {
    destroy() {
      window.clearTimeout(idleTimer)
      window.removeEventListener('pointermove', follow)
      current?.pause()
    },
  }
}

const TILT_DEGREES = 9

export const tilt = pointerAction((node) => ({
  enter: () => {},
  move(event) {
    const box = node.getBoundingClientRect()
    const horizontal = (event.clientX - box.left) / box.width - 0.5
    const vertical = (event.clientY - box.top) / box.height - 0.5
    animate(node, {
      rotateX: -vertical * TILT_DEGREES * 2,
      rotateY: horizontal * TILT_DEGREES * 2,
      perspective: 700,
      duration: 300,
      ease: 'outQuad',
    })
  },
  leave() {
    animate(node, { rotateX: 0, rotateY: 0, duration: 900, ease: 'outElastic(1, .6)' })
  },
}))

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
