import numpy as np
import matplotlib.pyplot as plt
import os

plt.rcParams['font.family'] = 'Arial'
root_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
print(root_path)
folder_path = root_path + "/a_DataResults/NumSimResults"
print(folder_path)

Wf_max = 4450
Mavg_rate_list = np.arange(0.00001,1,0.0001)

time_ax = [Wf_max/Mavg for Mavg in Mavg_rate_list]

m_1 = 0.0044
m_2 = 0.0117

fig, ax = plt.subplots(figsize=(10, 6), dpi=300)
plt.plot((np.array(time_ax)/1e6),Mavg_rate_list,linewidth = 3,color = 'red')
plt.vlines(x=((Wf_max/m_1)/1e6), ymin=0, ymax=m_1, color='gray', linestyles='dashed', linewidth=2)
plt.annotate("Min Mrate", xy=(0.001, m_1),fontsize = 15,color = 'red',weight = 'bold')
plt.vlines(x=((Wf_max/m_2)/1e6), ymin=0, ymax=m_2, color='gray', linestyles='dashed', linewidth=2)

plt.xlabel('Time (Myr)',fontsize = 18)
plt.yscale('log')
# plt.xscale('log')
plt.xlim(0,2)
plt.axhspan(0.0044, m_2, color='black', alpha=0.2)

plt.ylim(0,1)
plt.ylabel('Migration rate (m/year)',fontsize = 20)
ax.set_facecolor('#FAFAFA')
ax.tick_params(axis='both', which='major', labelsize=18)

plots_path = os.path.join(root_path,"a_Figures/Plots/SupMaterial")
fig_dir = f"{plots_path}/FigSXX_channels_lateral_migration"
fig.savefig(f"{fig_dir}.png", dpi=500)
