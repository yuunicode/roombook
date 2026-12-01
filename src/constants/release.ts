import releaseManifest from '../../app-release.json';

// 배포 버전. 서버 버전과 다르면 화면을 조용히 새로고침한다(useVersionRefresh). 화면에는 표시하지 않는다.
export const APP_VERSION = (releaseManifest as { currentVersion: string }).currentVersion;
