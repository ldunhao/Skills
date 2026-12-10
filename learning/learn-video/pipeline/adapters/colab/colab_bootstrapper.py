"""Bootstraps a Colab Pro GPU VM with CUDA 12 libs, POSIX-safe HF cache, and Remotion.

Key reliability fixes:
- Installs nvidia-cublas-cu12 + nvidia-cudnn-cu12 and wires all site-packages/nvidia/*/lib
  paths into LD_LIBRARY_PATH so ctranslate2/faster-whisper CUDA 12 works out of the box.
- Keeps HF_HOME on local POSIX SSD (/content/.cache/hf) instead of Google Drive FUSE
  (Drive FUSE breaks HuggingFace symlinks and .lock files), syncing a verified tarball
  atomically to/from Drive.
- Computes Remotion concurrency as max(2, floor(nproc * 0.85)) so 2-vCPU T4 VMs never drop
  to single-threaded concurrency=1.
"""

from __future__ import annotations

import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path

from pipeline.adapters.colab.colab_cli_client import ColabCliClient
from pipeline.domain.primitives import SessionName

REMOTE_BUNDLE_PATH = "/content/learn-video-bundle.tar.gz"
EXCLUDED_SEGMENTS: frozenset[str] = frozenset({"node_modules", "__pycache__", ".pytest_cache"})


@dataclass(frozen=True)
class ColabBootstrapper:
    """Uploads the clean skill bundle and initializes remote GPU + atomic Drive cache."""

    client: ColabCliClient
    skill_root: Path

    def bootstrap(self, session: SessionName, enable_drive_cache: bool) -> str:
        drive_mounted = self._maybe_mount_drive(session, enable_drive_cache)
        self._upload_skill_bundle(session)
        script = self._build_bootstrap_script(drive_mounted)
        outcome = self.client.execute_bash(session, script)
        if not outcome.succeeded():
            raise RuntimeError(f"Colab bootstrap failed:\n{outcome.combined_output()}")
        return outcome.combined_output()

    def _maybe_mount_drive(self, session: SessionName, enable_drive_cache: bool) -> bool:
        if not enable_drive_cache:
            return False
        return self.client.mount_drive(session)

    def _upload_skill_bundle(self, session: SessionName) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            archive_path = Path(temporary_dir) / "learn-video-bundle.tar.gz"
            self._create_archive(archive_path)
            self.client.upload_file(session, archive_path, REMOTE_BUNDLE_PATH)

    def _create_archive(self, archive_path: Path) -> None:
        with tarfile.open(archive_path, "w:gz") as archive:
            for folder_name in ("pipeline", "engine"):
                source_folder = self.skill_root / folder_name
                archive.add(source_folder, arcname=folder_name, filter=self._exclude_build_artifacts)

    @staticmethod
    def _exclude_build_artifacts(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
        parts = set(Path(info.name).parts)
        if parts.intersection(EXCLUDED_SEGMENTS):
            return None
        return info

    @staticmethod
    def _build_bootstrap_script(drive_mounted: bool) -> str:
        drive_flag = "1" if drive_mounted else "0"
        return f"""
set -euo pipefail
mkdir -p /content/learn-video /content/lessons /content/.cache/hf /content/.cache/npm
tar -xzf {REMOTE_BUNDLE_PATH} -C /content/learn-video

DRIVE_CACHE_DIR=""
DRIVE_ACTIVE=0
if [ "{drive_flag}" = "1" ] && [ -d /content/drive/MyDrive ]; then
  DRIVE_CACHE_DIR="/content/drive/MyDrive/.learn-video-cache"
  mkdir -p "$DRIVE_CACHE_DIR"
  DRIVE_ACTIVE=1
fi

# Restore HuggingFace cache onto local POSIX SSD (never point HF_HOME directly at Drive FUSE)
HF_TARBALL="$DRIVE_CACHE_DIR/hf-cache.tar.gz"
if [ "$DRIVE_ACTIVE" = "1" ] && [ -f "$HF_TARBALL" ] && [ -z "$(ls -A /content/.cache/hf 2>/dev/null)" ]; then
  if tar -tzf "$HF_TARBALL" >/dev/null 2>&1; then
    tar -xzf "$HF_TARBALL" -C /content/.cache/hf
  fi
  if ! tar -tzf "$HF_TARBALL" >/dev/null 2>&1; then
    echo "warning: removing corrupted Drive HF cache archive"
    rm -f "$HF_TARBALL"
  fi
fi

# System headless Chrome libs (espeak-ng installed lazily only when --tts kokoro is requested)
if ! dpkg -s libgbm1 >/dev/null 2>&1; then
  apt-get -qq update
  DEBIAN_FRONTEND=noninteractive apt-get -qq install -y \\
    libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 \\
    libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 >/dev/null
fi

# Ensure Node.js >= 20 for Remotion
NODE_MAJOR=$(node -v 2>/dev/null | sed -E 's/^v([0-9]+).*/\\1/' || echo 0)
if [ "${{NODE_MAJOR:-0}}" -lt 20 ]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash - >/dev/null 2>&1
  DEBIAN_FRONTEND=noninteractive apt-get -qq install -y nodejs >/dev/null
fi

# Python deps: faster-whisper + CUDA 12 runtime libs (cublas + cudnn) + edge-tts
if ! python3 -c "import faster_whisper, soundfile, edge_tts, nvidia.cublas, nvidia.cudnn" 2>/dev/null; then
  PKGS="faster-whisper soundfile numpy edge-tts nvidia-cublas-cu12 nvidia-cudnn-cu12"
  if command -v uv >/dev/null 2>&1; then
    uv pip install --system -q $PKGS
  fi
  if ! command -v uv >/dev/null 2>&1; then
    pip install -q $PKGS
  fi
fi

# Discover all CUDA 12 shared library folders installed under site-packages/nvidia/*/lib
NVIDIA_LIB_PATHS=$(python3 - <<'PY'
import glob, site
dirs = []
for root in site.getsitepackages():
    dirs.extend(sorted(glob.glob(f"{{root}}/nvidia/*/lib")))
print(":".join(dirs))
PY
)

# Compute optimal Remotion concurrency: at least 2 tabs even on 2-vCPU T4, ~85% on L4/A100
CPU_COUNT=$(nproc 2>/dev/null || echo 2)
CONCURRENCY=$(python3 -c "print(max(2, int($CPU_COUNT * 0.85)))")

cat > /content/learn-video/.colab_env <<EOF
export LEARN_VIDEO_IN_COLAB=1
export PYTHONPATH=/content/learn-video
export HF_HOME=/content/.cache/hf
export HUGGINGFACE_HUB_CACHE=/content/.cache/hf
export HF_HUB_DISABLE_TELEMETRY=1
export LEARN_VIDEO_DRIVE_CACHE_DIR=$DRIVE_CACHE_DIR
export npm_config_cache=/content/.cache/npm
export REMOTION_CONCURRENCY=$CONCURRENCY
export LD_LIBRARY_PATH=$NVIDIA_LIB_PATHS:\\${{LD_LIBRARY_PATH:-}}
EOF
source /content/learn-video/.colab_env

# Node / Remotion dependencies (verified atomic tarball cache on Drive -> local SSD)
PKG_HASH=$(sha256sum /content/learn-video/engine/package.json | awk '{{print $1}}')
NODE_TARBALL="$DRIVE_CACHE_DIR/node_modules-${{PKG_HASH:0:12}}.tar.gz"
if [ ! -d /content/learn-video/engine/node_modules ]; then
  if [ "$DRIVE_ACTIVE" = "1" ] && [ -f "$NODE_TARBALL" ]; then
    if tar -tzf "$NODE_TARBALL" >/dev/null 2>&1; then
      tar -xzf "$NODE_TARBALL" -C /content/learn-video/engine
    fi
    if ! tar -tzf "$NODE_TARBALL" >/dev/null 2>&1; then
      rm -f "$NODE_TARBALL"
    fi
  fi
  if [ ! -d /content/learn-video/engine/node_modules ]; then
    (cd /content/learn-video/engine && npm install --silent --no-audit --no-fund)
    if [ "$DRIVE_ACTIVE" = "1" ]; then
      tar -czf "${{NODE_TARBALL}}.tmp" -C /content/learn-video/engine node_modules
      mv -f "${{NODE_TARBALL}}.tmp" "$NODE_TARBALL"
    fi
  fi
fi

(cd /content/learn-video/engine && npx remotion browser ensure >/dev/null 2>&1 || true)

GPU_NAME=$(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null || echo "CPU")
echo "ok: Colab VM ready [$GPU_NAME] cpus=$CPU_COUNT concurrency=$CONCURRENCY drive_cache=$DRIVE_ACTIVE node=$(node -v)"
"""
