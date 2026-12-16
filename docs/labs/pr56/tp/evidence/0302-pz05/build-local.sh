set -eux
src=$(cat source.sha)
git clone -q --no-local --single-branch repo clean
git -C clean checkout -q --detach "$src"
git -C clean status --porcelain
git -C clean rev-parse HEAD
mkdir -p packages
docker run --rm --network none -v "$PWD/clean:/src:ro" -v "$PWD/packages:/out" -w /src golang:1.27.2-bookworm@sha256:5cf287a799e6b94384bad13d16b14904c531f51ba65792237e122ce42b392f61 bash services/processing/packaging/linux-arm64/build.sh
