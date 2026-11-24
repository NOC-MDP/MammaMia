from loguru import logger
import numpy as np

try:
    import parcels
except ImportError as e:
    logger.debug(f"optional dependency parcels is not installed: {e}")


@parcels.validate_kernel
def ArgoVerticalMovement(particles, fieldset):
    # Seabed depth (positive down, metres) at each particle's current position.
    # Evaluated for ALL particles once, then sliced with the same masks as the phases.
    # b_b = fieldset.bathy[particles.t, particles.z, particles.y, particles.x]
    # u_a = fieldset.U[particles.t, particles.z, particles.y, particles.x]
    # print("t:", particles.t, "z:", particles.z, "bathy(z=p.z):", b_b, "U:", u_a)

    bathy = fieldset.bathy[particles.t, particles.z, particles.y, particles.x]
    bathy = np.abs(bathy)                              # in case bathy is stored as negative elevation
    bathy = np.where(np.isnan(bathy), 1e9, bathy)      # NaN (e.g. land/masked) -> no constraint
    floor = bathy - fieldset.bathy_margin              # deepest allowed z (10 m above seabed)
    floor = np.maximum(floor, fieldset.mindepth)       # very shallow water: never go above the surface limit

    m0 = particles.cycle_phase == 0
    m1 = particles.cycle_phase == 1
    m2 = particles.cycle_phase == 2
    m3 = particles.cycle_phase == 3
    m4 = particles.cycle_phase == 4

    ptcls0, ptcls1, ptcls2, ptcls3, ptcls4 = (particles[m] for m in (m0, m1, m2, m3, m4))
    floor0, floor1, floor2 = floor[m0], floor[m1], floor[m2]

    # Phase 0: Sinking to drift depth (or 10 m above the seabed if that's shallower)
    target0 = np.minimum(fieldset.driftdepth, floor0)
    ptcls0.dz += fieldset.vertical_speed * ptcls0.dt
    next_phase = ptcls0.z + ptcls0.dz >= target0
    ptcls0.cycle_phase[next_phase] = 1
    ptcls0.dz[next_phase] = (target0 - ptcls0.z)[next_phase]  # avoid overshoot

    # Phase 1: Drifting at depth for drifttime seconds
    # If the float is carried into shallower water, lift it to stay 10 m above the bottom
    too_deep = ptcls1.z > floor1
    ptcls1.dz[too_deep] = (floor1 - ptcls1.z)[too_deep]
    ptcls1.drift_age += ptcls1.dt
    next_phase = ptcls1.drift_age >= fieldset.drifttime
    ptcls1.cycle_phase[next_phase] = 2
    ptcls1.drift_age[next_phase] = 0

    # Phase 2: Sinking to max depth (or 10 m above the seabed if that's shallower)
    target2 = np.minimum(fieldset.maxdepth, floor2)
    ptcls2.dz += fieldset.vertical_speed * ptcls2.dt
    next_phase = ptcls2.z + ptcls2.dz >= target2
    ptcls2.cycle_phase[next_phase] = 3
    ptcls2.dz[next_phase] = (target2 - ptcls2.z)[next_phase]

    # Phase 3: Rising to the surface
    ptcls3.dz -= fieldset.vertical_speed * ptcls3.dt
    next_phase = ptcls3.z + ptcls3.dz <= fieldset.mindepth
    ptcls3.cycle_phase[next_phase] = 4
    ptcls3.dz[next_phase] = (fieldset.mindepth - ptcls3.z)[next_phase]

    # Phase 4: Transmitting at surface until cycletime is reached
    next_phase = ptcls4.cycle_age >= fieldset.cycletime
    ptcls4.cycle_phase[next_phase] = 0
    ptcls4.cycle_age[next_phase] = 0

    particles.cycle_age += particles.dt