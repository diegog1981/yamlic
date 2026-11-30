"""Case finte varie per generare esempi: stanze, dispositivi con nomi realistici (anche tecnici), persone, sensori."""
import random
STANZE = ["soggiorno", "salotto", "cucina", "camera", "cameretta", "bagno", "ingresso", "corridoio", "studio", "giardino", "terrazzo", "garage", "taverna", "lavanderia"]
PERSONE = ["Luca", "Giulia", "Marco", "Sara", "Paolo", "Anna", "Davide", "Elena", "Matteo", "Chiara", "Andrea", "Francesca", "Roberto", "Laura", "Simone", "Marta"]


def S(e, s="off", **a):
    return {"entity_id": e, "state": s, "attributes": a}


def casa(seed):
    r = random.Random(seed)
    stanze = r.sample(STANZE, r.randint(4, 9))
    st = [S("zone.home", "1", friendly_name="Casa"), S("sun.sun", "above_horizon", friendly_name="Sole"),
          S("weather.casa", "sunny", friendly_name="Meteo casa", temperature=18)]
    persone = r.sample(PERSONE, r.randint(1, 3))
    for p in persone:
        st.append(S("person." + p.lower(), "home", friendly_name=p))
    hx = lambda: "%010x" % r.getrandbits(40)
    for s_ in stanze:
        stile = r.random()
        if stile < 0.45:
            st.append(S("light.%s" % s_, friendly_name="Luce %s" % s_))
        elif stile < 0.65:
            st.append(S("light.lampadario_%s" % s_, friendly_name="Lampadario %s" % s_))
        elif stile < 0.85:
            st.append(S("switch.%s_sonoff_%s_1" % (s_, hx()), friendly_name=s_.capitalize()))
        else:
            st.append(S("light.shelly_%s" % s_, friendly_name="Luci %s" % s_))
        if r.random() < 0.3:
            st.append(S("light.faretti_%s" % s_, friendly_name="Faretti %s" % s_))
        if s_ not in ("giardino", "terrazzo", "garage", "corridoio", "ingresso") and r.random() < 0.6:
            st.append(S("cover.tapparella_%s" % s_, "open", friendly_name="Tapparella %s" % s_))
        if r.random() < 0.35:
            st.append(S("binary_sensor.movimento_%s" % s_, friendly_name="Movimento %s" % s_, device_class="motion"))
        if s_ not in ("giardino", "terrazzo") and r.random() < 0.4:
            st.append(S("sensor.temperatura_%s" % s_, "20.5", friendly_name="Temperatura %s" % s_, device_class="temperature", unit_of_measurement="°C"))
        if s_ in ("camera", "cameretta", "soggiorno", "salotto", "studio") and r.random() < 0.3:
            st.append(S("binary_sensor.finestra_%s" % s_, friendly_name="Finestra %s" % s_, device_class="window"))
        if r.random() < 0.2:
            st.append(S("fan.ventola_%s" % s_, friendly_name="Ventola %s" % s_))
        if s_ in ("soggiorno", "salotto", "camera", "studio") and r.random() < 0.25:
            st.append(S("climate.%s" % s_, "heat", friendly_name="Termostato %s" % s_, hvac_modes=["off", "heat"]))
        if r.random() < 0.2:
            st.append(S("switch.presa_%s" % s_, friendly_name="Presa %s" % s_))
    # nomi che si confondono (errori veri visti sulle case reali)
    if "ingresso" in stanze and "bagno" in stanze and r.random() < 0.5:
        st.append(S("switch.bagno_ingresso_bagno", friendly_name="Ingresso bagno"))
    for s_ in stanze:
        if r.random() < 0.25:
            st.append(S("light.lampada_%s" % s_, friendly_name="Lampada %s" % s_))
    if r.random() < 0.3:
        st.append(S("light.led_tv_%s" % r.choice(stanze), friendly_name="LED sotto TV"))
    # dispositivi per gli eventi che le regole non sanno fare
    if r.random() < 0.4:
        st.append(S("sensor.lavatrice_potenza", "0", friendly_name="Lavatrice potenza", device_class="power", unit_of_measurement="W"))
    if r.random() < 0.3:
        st.append(S("sensor.lavastoviglie_potenza", "0", friendly_name="Lavastoviglie potenza", device_class="power", unit_of_measurement="W"))
    if r.random() < 0.35:
        st.append(S("binary_sensor.campanello", friendly_name="Campanello"))
    if r.random() < 0.35:
        st.append(S("sensor.sensore_porta_batteria", "80", friendly_name="Batteria sensore porta", device_class="battery", unit_of_measurement="%"))
    if r.random() < 0.3:
        s_ = r.choice(stanze)
        st.append(S("sensor.luminosita_%s" % s_, "200", friendly_name="Luminosita %s" % s_, device_class="illuminance", unit_of_measurement="lx"))
    if r.random() < 0.8:
        st.append(S("binary_sensor.porta_ingresso", friendly_name="Porta ingresso", device_class="door"))
    if r.random() < 0.5:
        st.append(S("media_player.tv_salotto", friendly_name="TV salotto"))
    return st, persone, stanze
