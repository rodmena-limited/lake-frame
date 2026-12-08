# Developer entry points. Everything runs in the Linux images under docker/ (Linux first:
# SPEC 1, section 2). ARCH selects the image: arm64 (native here) or amd64 (emulated).
ARCH   ?= arm64
IMAGE  := lake-frame-dev:$(ARCH)
DOCKER := docker run --rm --platform linux/$(ARCH) -v "$(CURDIR)":/src:ro
PYS    ?=

.PHONY: image image-tsan image-asan matrix shell

image:
	docker build --platform linux/$(ARCH) -f docker/Dockerfile.dev -t $(IMAGE) .

image-tsan: image
	docker build --platform linux/$(ARCH) --build-arg BASE=$(IMAGE) -f docker/Dockerfile.tsan -t lake-frame-tsan:$(ARCH) .

image-asan: image
	docker build --platform linux/$(ARCH) --build-arg BASE=$(IMAGE) -f docker/Dockerfile.asan -t lake-frame-asan:$(ARCH) .

# M0 gate: build and test on every interpreter with GCC and clang (PYS=cp314t narrows it).
matrix:
	$(DOCKER) $(IMAGE) sh /src/tools/dev_test.sh $(PYS)

shell:
	docker run --rm -it --platform linux/$(ARCH) -v "$(CURDIR)":/src $(IMAGE) bash
