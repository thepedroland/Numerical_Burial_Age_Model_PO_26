from z_AuxData_Scripts.aux_pyScripts.models_constants import decay_be,decay_al
import math
from z_AuxData_Scripts.aux_pyScripts.misc_functions import load_dataset
from z_AuxData_Scripts.aux_pyScripts.produce_burial_exposure_model import burial_exposure_model

bl = burial_exposure_model()

all_sample_names,all_n10,all_n26,all_description_sample = load_dataset()
for sample_id, measured_N10,measured_N26,description_sample in zip(all_sample_names,all_n10,all_n26,all_description_sample):
    if description_sample == "flood":
        time = bl.burial_decay_time(measured_N10,measured_N26)

        corrected_N10 = measured_N10*(math.e**(decay_be*time))
        corrected_N26 = measured_N26*(math.e**(decay_al*time))

        print(sample_id,corrected_N10,corrected_N26,time)
