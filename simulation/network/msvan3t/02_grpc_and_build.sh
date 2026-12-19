#!/bin/bash
step(){ echo "=== STEP $1 $(date +%T)"; }
fail(){ echo "=== FAIL $1 $(date +%T)"; exit 1; }
export DEBIAN_FRONTEND=noninteractive
step remove-apt-grpc; sudo -E apt-get remove -y -qq libgrpc++-dev libprotobuf-dev protobuf-compiler protobuf-compiler-grpc > ~/aptrm.log 2>&1 || fail remove-apt-grpc
step grpc-clone; cd ~ && rm -rf grpc && git clone -q --depth 1 -b v1.60.0 https://github.com/grpc/grpc && cd grpc && git submodule update -q --init --depth 1 > ~/grpc-sub.log 2>&1 || fail grpc-clone
step grpc-build; mkdir -p cmake/build && cd cmake/build && cmake ../.. -DCMAKE_BUILD_TYPE=Release -DgRPC_INSTALL=ON -DgRPC_BUILD_TESTS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DBUILD_SHARED_LIBS=ON -DCMAKE_INSTALL_PREFIX=/usr/local -G Ninja > ~/grpc-cmake.log 2>&1 && ninja -j6 > ~/grpc-build.log 2>&1 || fail grpc-build
step grpc-install; sudo ninja install > ~/grpc-install.log 2>&1 && sudo ldconfig || fail grpc-install
/usr/local/bin/protoc --version
step configure; cd ~/ms-van3t/ns-3-dev && rm -rf cmake-cache && ./ns3 configure --build-profile=optimized --enable-examples --disable-tests --disable-python --disable-werror > ~/configure.log 2>&1 || fail configure
step build; ./ns3 build -j6 > ~/ns3build.log 2>&1 || fail build
echo "=== DONE $(date +%T)"
