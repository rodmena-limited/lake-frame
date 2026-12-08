# Developer entry points. Everything runs in the Linux images under docker/ (Linux first:
# SPEC 1, section 2). ARCH selects the image: arm64 (native here) or amd64 (emulated).
ARCH   ?= arm64
IMAGE  := lake-frame-dev:$(ARCH)
DOCKER := docker run --rm --platform linux/$(ARCH) -v "$(CURDIR)":/src:ro
PYS    ?=

.PHONY: image image-tsan image-asan matrix ctest asan stress shell

image:
	docker build --platform linux/$(ARCH) -f docker/Dockerfile.dev -t $(IMAGE) .

image-tsan: image
	docker build --platform linux/$(ARCH) --build-arg BASE=$(IMAGE) -f docker/Dockerfile.tsan -t lake-frame-tsan:$(ARCH) .

image-asan: image
	docker build --platform linux/$(ARCH) --build-arg BASE=$(IMAGE) -f docker/Dockerfile.asan -t lake-frame-asan:$(ARCH) .

# Build and test on every interpreter with GCC and clang, then test the installed wheel
# from outside the tree (PYS=cp314t narrows it).
matrix:
	$(DOCKER) $(IMAGE) sh /src/tools/dev_test.sh $(PYS)

# C tests of the core with GCC, clang, and clang with ASAN and UBSAN (REQ-SYS-008).
ctest:
	$(DOCKER) $(IMAGE) sh /src/tools/c_test.sh

# The Python suite against an ASAN and UBSAN build, under the ASAN debug CPython.
asan:
	$(DOCKER) lake-frame-asan:$(ARCH) sh -c 'mkdir /w && tar -C /src --exclude=.git --exclude=build -cf - . | tar -C /w -xf - \
	  && cd /w && CC=clang LKF_BUILD=asan /opt/venv/asan/bin/python setup.py -q build_ext --inplace \
	  && PYTHONPATH=src /opt/venv/asan/bin/python -m pytest -p no:cacheprovider tests'

# Q4 stress gate: 16 threads for 10 s, then the writer-thread test for 10 s, on each
# interpreter (PYS=cp314t narrows it).
stress:
	$(DOCKER) $(IMAGE) sh /src/tools/stress_test.sh $(PYS)

shell:
	docker run --rm -it --platform linux/$(ARCH) -v "$(CURDIR)":/src $(IMAGE) bash
