#----Import modules----#
import math
import numpy as np
import matlab.engine
import os
from z_AuxData_Scripts.aux_pyScripts import models_constants as constants

class cosmo_production:

    def __init__(self):
        for key, value in vars(constants).items():
            setattr(self, key, value)

        path_add = (os.path.dirname(os.path.dirname(os.path.realpath(__file__)))+"/aux_MatlabScripts")
        # print(path_add)
        self.eng = matlab.engine.start_matlab()
        self.eng.addpath(path_add)

    def _to_flat_list(self,x):
        if isinstance(x, (int, float)):
            return [float(x)]
        return np.array(x, dtype=float).flatten().tolist()

    def LSDn_var_production_nuclides(self, time_list, Rc_value, z_cm_list=None,shielding_list=None,lam_eff_list=None):

        if shielding_list is not None:
            z_gcm2_list = [z_cm * self.density for z_cm in z_cm_list]  # depth in z_cm in cm converted to g/z_cm2

            p_al_spa_list = [
                (self.A0 * s0) * math.exp(-z_cm * self.density / lam_eff)
                for s0,lam_eff,z_cm in zip(shielding_list,lam_eff_list,z_cm_list)
            ]
            p_be_spa_list = [
                (self.B0 * s0) * math.exp(-z_cm * self.density / lam_eff)
                for s0,lam_eff,z_cm in zip(shielding_list,lam_eff_list,z_cm_list)
            ]

        else:
            z_gcm2_list = [z_cm * self.density for z_cm in z_cm_list]  # depth in z_cm in cm converted to g/z_cm2

            p_al_spa_list = [
                self.A0 * math.exp(-z_cm * self.density / self.L0)
                for z_cm in z_gcm2_list]
            p_be_spa_list = [
                self.B0  * math.exp(-z_cm * self.density / self.L0)
                for z_cm in z_gcm2_list]

        # Be production by muons
        P_neg_muons_be, P_fast_muons_be = self.eng.LSDn_calc_muon_prod(
            matlab.double(time_list), matlab.double(z_gcm2_list),
            str('be'), str(Rc_value), nargout=2
        )
        P_neg_muons_be_list = self._to_flat_list(P_neg_muons_be)
        P_fast_muons_be_list = self._to_flat_list(P_fast_muons_be)

        # Al production by muons
        P_neg_muons_al, P_fast_muons_al = self.eng.LSDn_calc_muon_prod(
            matlab.double(time_list), matlab.double(z_gcm2_list),
            str('al'), str(Rc_value), nargout=2
        )
        P_neg_muons_al_list = self._to_flat_list(P_neg_muons_al)
        P_fast_muons_al_list = self._to_flat_list(P_fast_muons_al)
        # P_neg_muons_al_list = np.zeros(len(P_neg_muons_al_list))
        # P_fast_muons_al_list = np.zeros(len(P_fast_muons_al_list))

        # P_neg_muons_be_list = np.zeros(len(P_neg_muons_al_list))
        # P_fast_muons_be_list = np.zeros(len(P_fast_muons_al_list))

        # Elementwise totals (NOT list concatenation)
        prod_total_be_list = [
            n + f + s for n, f, s in zip(P_neg_muons_be_list, P_fast_muons_be_list, p_be_spa_list)
        ]
        prod_total_al_list = [
            n + f + s for n, f, s in zip(P_neg_muons_al_list, P_fast_muons_al_list, p_al_spa_list)
        ]

        return ((prod_total_be_list, p_be_spa_list, P_neg_muons_be_list, P_fast_muons_be_list),
                (prod_total_al_list, p_al_spa_list, P_neg_muons_al_list, P_fast_muons_al_list), 0)

    # Calculate nuclide concentration
    def concentration_nuclide(self, prod_total: float, dt: float, N_initial: float, decay: float) -> float:
        initial_n_decay = N_initial * np.exp(-dt * decay)
        prod_and_prod_decay = (prod_total / decay) * (1 - np.exp(-dt * decay))

        # N_initial in at/g, prod_total in at/yr/g, time in yr, tau in yr
        final_concentration = initial_n_decay + prod_and_prod_decay

        return final_concentration

    ##--Functions to calcute exposure zones
    def constant_exposure_be(self,time,Rc_value='free',z_cm=0.0):
        if time == 0:
            self.data_prod_0_be,_,Rc = self.LSDn_var_production_nuclides([0],Rc_value=Rc_value,z_cm_list=[z_cm])

        prod_be_list = [self.data_prod_0_be[1],self.data_prod_0_be[2],self.data_prod_0_be[3]]
        prod_be = 0.0
        for prod_rate in prod_be_list:
            result_be = ((prod_rate[0]) / self.decay_be) * (1- (math.exp(-time * self.decay_be)))
            # prod_rate in at/yr/g, decay_be in yr^-1, result_be in at/g
            prod_be += result_be

        return prod_be

    def constant_exposure_al(self, time,Rc_value='free',z_cm=0.0):
        #calculates production rate for aluminium at constant exposure (z=0) and using t=0 as the initial timestep -
        #the production rate is the same for all timesteps, so we only need to calculate it once.
        if time == 0:
            _, self.data_prod_0_al,Rc = self.LSDn_var_production_nuclides([0],Rc_value=Rc_value,z_cm_list=[z_cm])

        prod_al_list = [self.data_prod_0_al[1], self.data_prod_0_al[2],self.data_prod_0_al[3]]
        prod_al = 0.0
        for prod_rate in prod_al_list:
            result_al = (prod_rate[0] / self.decay_al) *  (1-(math.exp(-time * self.decay_al)))
            # prod_rate in at/yr/g, decay_be in yr^-1, result_be in at/g
            prod_al += result_al
        return  prod_al

    def steady_erosion_be(self,erosion):
        
        prod_be_list = [self.data_prod_0_be[1], self.data_prod_0_be[2],self.data_prod_0_be[3]]
        prod_be = 0.0

        for prod_rate,attenuation_length in zip(prod_be_list,self.L):
            effective_lambda = (erosion * self.density / attenuation_length) + self.decay_be
            result_be = (prod_rate[0] / effective_lambda) #dunai book,93
            prod_be += result_be

        return prod_be

    def steady_erosion_al(self, erosion):
        prod_al_list = [self.data_prod_0_al[1], self.data_prod_0_al[2],self.data_prod_0_al[3]]
        prod_al = 0.0

        for prod_rate, attenuation_length in zip(prod_al_list, self.L):
            effective_lambda = (erosion * self.density / attenuation_length) + self.decay_al
            result_al = (prod_rate[0] / effective_lambda)
            prod_al += result_al

        return prod_al

    def burial_lines_be(self,erosion,time):
        prod_be_list = [self.data_prod_0_be[1], self.data_prod_0_be[2],self.data_prod_0_be[3]]

        prod_be = 0.0

        for prod_rate,attenuation_length in zip(prod_be_list,self.L):
            effective_lambda = (erosion * self.density / attenuation_length) + self.decay_be
            result_be = (prod_rate[0] / effective_lambda) *  (math.exp(-time * self.decay_be))
            prod_be += result_be

        return prod_be

    def burial_lines_al(self, erosion,time):

        prod_al_list = [self.data_prod_0_al[1], self.data_prod_0_al[2],self.data_prod_0_al[3]]
        prod_al = 0.0

        for prod_rate, attenuation_length in zip(prod_al_list, self.L):

            effective_lambda = (erosion * self.density / attenuation_length) + self.decay_al
            result_al = (prod_rate[0] / effective_lambda) *  (math.exp(-time * self.decay_al))
            prod_al += result_al

        return prod_al
