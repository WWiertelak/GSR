import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np


def plot_data(time_column, df1, df2, df3, name1, name2, name3):
    fig, axes = plt.subplots(4, 1, figsize=(10, 8), sharex=True)

    data_list = [(df1, name1, 'blue'), 
                (df2, name2, 'green'), 
                (df3, name3, 'red')]

    for i, (df, name, color) in enumerate(data_list):
        axes[i].plot(df[time_column], df['MICROSIEMENS'], label=name, color=color)
        axes[i].set_ylabel('Microsiemens')
        axes[i].set_title(name)
        axes[i].grid(False)

        if time_column == 'time':
            axes[i].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
        else:
            axes[i].set_xlabel("Time (minutes)")
            axes[i].xaxis.set_major_locator(plt.MaxNLocator(integer=True))

    axes[3].plot(df1[time_column], df1['MICROSIEMENS'], label=name1, color='blue')
    axes[3].plot(df2[time_column], df2['MICROSIEMENS'], label=name2, color='green')
    axes[3].plot(df3[time_column], df3['MICROSIEMENS'], label=name3, color='red')
    axes[3].set_ylabel('Microsiemens')
    axes[3].set_title('Overlay')
    axes[3].legend(loc='upper right')
    axes[3].grid(False)

    if time_column == 'time':
        axes[3].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
        axes[3].set_xlabel("Time")
    else:
        axes[3].set_xlabel("Time (minutes)")
        axes[3].xaxis.set_major_locator(plt.MaxNLocator(integer=True))

    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.show()

def despike_absjump(df, column="MICROSIEMENS", delta_thresh=0.0, win=3):
    x = df[column].to_numpy(copy=True)
    n = len(x)

    mask = np.zeros(n, dtype=bool)
    i = 1
    while i < n:
        if abs(x[i] - x[i - 1]) > delta_thresh:
            start = i
            end = min(i + win, n)
            x[start:end] = x[i - 1]
            mask[start:end] = True
            i = end
        else:
            i += 1

    out_df = df.copy()
    out_df[column] = x
    return out_df, mask

def plot_data_5(time_column, df1, df2, df3, df4, df5, name1, name2, name3, name4, name5):
    fig, axes = plt.subplots(6, 1, figsize=(12, 14), sharex=True)

    data_list = [(df1, name1, 'blue'), 
                (df2, name2, 'green'), 
                (df3, name3, 'red'),
                (df4, name4, 'purple'),
                (df5, name5, 'orange')]

    for i, (df, name, color) in enumerate(data_list):
        axes[i].plot(df[time_column], df['MICROSIEMENS'], label=name, color=color)
        axes[i].set_ylabel('Microsiemens')
        axes[i].set_title(name)
        axes[i].grid(False)

        if time_column == 'time':
            axes[i].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
        else:
            axes[i].set_xlabel("Time (minutes)")
            axes[i].xaxis.set_major_locator(plt.MaxNLocator(integer=True))

    # Overlay plot
    for df, name, color in data_list:
        axes[5].plot(df[time_column], df['MICROSIEMENS'], label=name, color=color)
    
    axes[5].set_ylabel('Microsiemens')
    axes[5].set_title('Overlay')
    axes[5].legend(loc='upper right')
    axes[5].grid(False)

    if time_column == 'time':
        axes[5].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
        axes[5].set_xlabel("Time")
    else:
        axes[5].set_xlabel("Time (minutes)")
        axes[5].xaxis.set_major_locator(plt.MaxNLocator(integer=True))

    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.show()

def plot_data_7(time_column, df1, df2, df3, df4, df5, df6, df7, name1, name2, name3, name4, name5, name6, name7):
    fig, axes = plt.subplots(8, 1, figsize=(12, 16), sharex=True)

    data_list = [(df1, name1, 'blue'), 
                (df2, name2, 'green'), 
                (df3, name3, 'red'),
                (df4, name4, 'purple'),
                (df5, name5, 'orange'),
                (df6, name6, 'brown'),
                (df7, name7, 'pink')]

    for i, (df, name, color) in enumerate(data_list):
        axes[i].plot(df[time_column], df['MICROSIEMENS'], label=name, color=color)
        axes[i].set_ylabel('Microsiemens')
        axes[i].set_title(name)
        axes[i].grid(False)

        if time_column == 'time':
            axes[i].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
        else:
            axes[i].set_xlabel("Time (minutes)")
            axes[i].xaxis.set_major_locator(plt.MaxNLocator(integer=True))

    # Overlay plot
    for df, name, color in data_list:
        axes[7].plot(df[time_column], df['MICROSIEMENS'], label=name, color=color)
    
    axes[7].set_ylabel('Microsiemens')
    axes[7].set_title('Overlay')
    axes[7].legend(loc='upper right')
    axes[7].grid(False)

    if time_column == 'time':
        axes[7].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
        axes[7].set_xlabel("Time")
    else:
        axes[7].set_xlabel("Time (minutes)")
        axes[7].xaxis.set_major_locator(plt.MaxNLocator(integer=True))

    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.show()