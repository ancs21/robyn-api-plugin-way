// rustimport:pyo3
//: [dependencies]
//: pyo3 = { version = "0.29", features = ["extension-module"] }
//
// Compiled on first import by rustimport. The directive above MUST be line 1.
// pyo3 is pinned to 0.29 (the template default 0.18 predates Python 3.14).

use pyo3::prelude::*;

/// Count primes below n by trial division. A tight CPU-bound loop: the kind of
/// work where Rust beats Python by ~50-100x. (Network calls are NOT this.)
#[pyfunction]
fn count_primes(n: u64) -> u64 {
    let mut count = 0u64;
    let mut k = 2u64;
    while k < n {
        let mut is_prime = true;
        let mut d = 2u64;
        while d * d <= k {
            if k % d == 0 {
                is_prime = false;
                break;
            }
            d += 1;
        }
        if is_prime {
            count += 1;
        }
        k += 1;
    }
    count
}

// Own pymodule (new Bound API). rustimport only auto-generates one if absent,
// and its auto-gen uses the old &PyModule signature, which won't build on 0.29.
#[pymodule]
fn native_compute(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(count_primes, m)?)?;
    Ok(())
}
