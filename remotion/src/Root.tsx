import React from 'react';
import {Composition} from 'remotion';
import {Episode, EpisodeProps} from './Episode';

const fallback: EpisodeProps = {width: 1080, height: 1920, fps: 30, durationInFrames: 30, shots: [], words: [], captions: true};

export const RemotionRoot: React.FC = () => (
  <Composition
    id="Episode"
    component={Episode}
    width={1080}
    height={1920}
    fps={30}
    durationInFrames={30}
    defaultProps={fallback}
    calculateMetadata={({props}) => ({
      width: props.width,
      height: props.height,
      fps: props.fps,
      durationInFrames: props.durationInFrames,
    })}
  />
);
