import matplotlib.pyplot as plt
import matplotlib.dates as mdates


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
