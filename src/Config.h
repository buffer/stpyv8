#pragma once

// Enable the built-in Python property support
#define SUPPORT_PROPERTY 1

// Enable the object lifecycle tracing support
#define SUPPORT_TRACE_LIFECYCLE 1

// ICU data file

#if defined(__linux)
#  define ICU_DATA_SYSTEM "/usr/share/stpyv8/icudtl.dat"
#  define ICU_DATA_USER   ".local/share/stpyv8/icudtl.dat"
#elif defined(__APPLE__)
#  define ICU_DATA_SYSTEM "/Library/Application Support/STPyV8/icudtl.dat"
#  define ICU_DATA_USER   "Library/Application Support/STPyV8/icudtl.dat"
#elif defined(_WIN32)
#  define ICU_DATA_SYSTEM "\\STPyV8\\icudtl.dat"
#  define ICU_DATA_USER   "\\STPyV8\\icudtl.dat"
#elif defined (_WIN64)
#  define ICU_DATA_SYSTEM "\\STPyV8\\icudtl.dat"
#  define ICU_DATA_USER   "\\STPyV8\\icudtl.dat"
#else
#  define ICU_DATA_SYSTEM nullptr
#  define ICU_DATA_USER   nullptr
#endif

// V8 >= 14.x requires a type tag on v8::External::New / v8::External::Value.
// Older V8 releases do not have the tag parameter, so hide the difference here.
#include "v8-version.h"
#if V8_MAJOR_VERSION >= 14
#  define STPYV8_EXTERNAL_TAG v8::kExternalPointerTypeTagDefault
#  define STPYV8_EXTERNAL_NEW_TAG , v8::kExternalPointerTypeTagDefault
#  define STPYV8_SETTER_INFO v8::PropertyCallbackInfo<v8::Boolean>
#else
#  define STPYV8_EXTERNAL_TAG
#  define STPYV8_EXTERNAL_NEW_TAG
#  define STPYV8_SETTER_INFO v8::PropertyCallbackInfo<void>
#endif
