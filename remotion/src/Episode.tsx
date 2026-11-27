import React, {useMemo, useState} from 'react';
import {
  AbsoluteFill, OffthreadVideo, Sequence, continueRender, delayRender, interpolate, staticFile, useCurrentFrame, useVideoConfig, Easing,
} from 'remotion';

export type Shot = {src: string; from: number; dur: number; motion: 'in' | 'out' | 'pan'};
export type Word = {text: string; start: number; end: number};
export type Card = {from: number; dur: number; title: string; kicker?: string};
export type EpisodeProps = {width: number; height: number; fps: number; durationInFrames: number; shots: Shot[]; words: Word[]; captions: boolean; cards?: Card[]};

// Brand palette (master plan): deep navy, cyan, gold.
const NAVY = '#0B132B';
const CYAN = '#00E5FF';
const GOLD = '#FF9E00';
const XFADE = 8; // frames

// Load Montserrat from /public so captions render identically on every machine.
const FONT = 'CFSMontserrat';
let fontPromise: Promise<void> | null = null;
const useBrandFont = () => {
  const [handle] = useState(() => delayRender('Loading Montserrat'));
  if (!fontPromise) {
    const face = new FontFace(FONT, `url(${staticFile('fonts/Montserrat.ttf')})`, {weight: '100 900'});
    fontPromise = face.load().then((f) => { (document.fonts as any).add(f); });
  }
  fontPromise.then(() => continueRender(handle));
};

const ShotLayer: React.FC<{shot: Shot; first: boolean}> = ({shot, first}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const total = Math.max(1, shot.dur * fps + XFADE);
  const p = Easing.inOut(Easing.sin)(Math.min(1, frame / total));
  let scale = 1;
  let tx = 0;
  if (shot.motion === 'in') scale = 1.0 + 0.12 * p;
  if (shot.motion === 'out') scale = 1.12 - 0.12 * p;
  if (shot.motion === 'pan') { scale = 1.14; tx = interpolate(p, [0, 1], [-4.5, 4.5]); }
  const opacity = first ? 1 : interpolate(frame, [0, XFADE], [0, 1], {extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{opacity, overflow: 'hidden'}}>
      <OffthreadVideo
        src={staticFile(shot.src)}
        muted
        style={{width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${scale}) translateX(${tx}%)`}}
      />
    </AbsoluteFill>
  );
};

type Group = {words: Word[]; start: number; until: number};
const buildGroups = (words: Word[]): Group[] => {
  const groups: Group[] = [];
  let cur: Word[] = [];
  words.forEach((w, i) => {
    const prev = words[i - 1];
    const chars = cur.reduce((n, x) => n + x.text.length + 1, 0) + w.text.length;
    if (cur.length && (cur.length >= 3 || chars > 15 || (prev && w.start - prev.end > 0.22))) {
      groups.push({words: cur, start: cur[0].start, until: 0});
      cur = [];
    }
    cur.push(w);
  });
  if (cur.length) groups.push({words: cur, start: cur[0].start, until: 0});
  groups.forEach((g, i) => {
    const last = g.words[g.words.length - 1];
    g.until = i + 1 < groups.length ? Math.min(groups[i + 1].start, last.end + 0.6) : last.end + 0.35;
  });
  return groups;
};

const Captions: React.FC<{words: Word[]}> = ({words}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const t = frame / fps;
  const groups = useMemo(() => buildGroups(words), [words]);
  const g = groups.find((x) => t >= x.start - 0.03 && t < x.until);
  if (!g) return null;
  const pop = interpolate(t - g.start, [0, 0.12], [0.86, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.back(2))});
  const vertical = height > width;
  return (
    <AbsoluteFill style={{alignItems: 'center'}}>
      <div style={{
        position: 'absolute', top: vertical ? height * 0.6 : height * 0.78, width: width * 0.86, textAlign: 'center',
        transform: `scale(${pop})`, fontFamily: FONT, fontWeight: 800, fontSize: vertical ? 78 : 64, lineHeight: 1.12,
        textTransform: 'uppercase', letterSpacing: 1,
      }}>
        {g.words.map((w, i) => {
          const next = g.words[i + 1];
          const active = t >= w.start && t < (next ? next.start : g.until);
          return (
            <span key={i} style={{
              color: active ? GOLD : '#FFFFFF', margin: '0 18px', display: 'inline-block',
              WebkitTextStroke: '10px rgba(11,19,43,0.94)', paintOrder: 'stroke fill',
              textShadow: active ? `0 0 22px ${CYAN}88, 0 6px 18px rgba(0,0,0,0.65)` : '0 6px 18px rgba(0,0,0,0.65)',
              transform: active ? 'scale(1.07)' : 'none',
            }}>{w.text}</span>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

const SectionCard: React.FC<{card: Card}> = ({card}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const total = card.dur * fps;
  const inP = interpolate(frame, [0, 0.45 * fps], [0, 1], {extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  const outP = interpolate(frame, [total - 0.4 * fps, total], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const o = Math.min(inP, outP);
  const vertical = height > width;
  return (
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center'}}>
      <div style={{
        opacity: o, transform: `translateY(${(1 - inP) * 30}px)`, background: 'rgba(11,19,43,0.80)', borderTop: `6px solid ${CYAN}`,
        padding: vertical ? '36px 48px' : '34px 64px', maxWidth: width * 0.78, textAlign: 'center', fontFamily: FONT,
        boxShadow: `0 0 60px ${CYAN}33`,
      }}>
        {card.kicker ? <div style={{color: CYAN, fontWeight: 700, fontSize: vertical ? 34 : 30, letterSpacing: 6, textTransform: 'uppercase', marginBottom: 12}}>{card.kicker}</div> : null}
        <div style={{color: '#FFFFFF', fontWeight: 800, fontSize: vertical ? 64 : 62, lineHeight: 1.1}}>{card.title}</div>
        <div style={{width: 120, height: 5, background: GOLD, margin: '20px auto 0'}} />
      </div>
    </AbsoluteFill>
  );
};

export const Episode: React.FC<EpisodeProps> = ({shots, words, captions, fps, cards}) => {
  useBrandFont();
  return (
    <AbsoluteFill style={{backgroundColor: NAVY}}>
      {shots.map((s, i) => {
        const from = Math.round(s.from * fps);
        const dur = Math.round(s.dur * fps) + (i + 1 < shots.length ? XFADE : 0);
        return (
          <Sequence key={i} from={from} durationInFrames={dur} layout="none">
            <ShotLayer shot={s} first={i === 0} />
          </Sequence>
        );
      })}
      {/* soft vignette + darker band behind captions for readability */}
      <AbsoluteFill style={{background: 'radial-gradient(ellipse at center, rgba(0,0,0,0) 55%, rgba(0,0,0,0.45) 100%)'}} />
      <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(0,0,0,0) 50%, rgba(0,0,0,0.28) 62%, rgba(0,0,0,0) 78%)'}} />
      {(cards || []).map((c, i) => (
        <Sequence key={`card${i}`} from={Math.round(c.from * fps)} durationInFrames={Math.max(1, Math.round(c.dur * fps))} layout="none">
          <SectionCard card={c} />
        </Sequence>
      ))}
      {captions ? <Captions words={words} /> : null}
    </AbsoluteFill>
  );
};
